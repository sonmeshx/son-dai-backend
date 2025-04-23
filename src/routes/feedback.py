import sys
sys.dont_write_bytecode = True

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Query
from pydantic import HttpUrl
from typing import Optional, List
import logging
import os
import uuid # For generating screenshot filenames
from fastapi.responses import RedirectResponse # Use RedirectResponse for S3 URLs
from models.feedback import Feedback # Import the model
from async_mongo_client import engine # Import the engine
from auth import get_current_user
import boto3 # Import boto3
from botocore.exceptions import ClientError # Import ClientError for handling S3 errors
from config import config # Import config

# Configure logging
logger = logging.getLogger(__name__)

# Initialize S3 client
s3_client = None
if config.s3_bucket_name: # Only initialize if bucket name is configured
    try:
        s3_client = boto3.client(
            's3',
            region_name=config.s3_region,
            aws_access_key_id=config.aws_access_key_id, # Will be None if not set
            aws_secret_access_key=config.aws_secret_access_key # Will be None if not set
        )
        # Test connection/credentials by checking bucket existence
        s3_client.head_bucket(Bucket=config.s3_bucket_name)
        logger.info(f"Successfully connected to S3 bucket: {config.s3_bucket_name}")
    except ClientError as e:
        logger.error(f"Failed to connect to S3 bucket '{config.s3_bucket_name}': {e}. S3 upload/download will fail.")
        s3_client = None # Ensure client is None if connection fails
    except Exception as e:
        logger.error(f"An unexpected error occurred during S3 initialization: {e}. S3 upload/download will fail.")
        s3_client = None
else:
    logger.warning("S3_BUCKET_NAME is not configured. Screenshot functionality will be disabled.")

# Define upload directory (consider making this configurable)
# UPLOAD_DIRECTORY = "uploads/feedback_screenshots" # No longer needed for S3
# os.makedirs(UPLOAD_DIRECTORY, exist_ok=True) # No longer needed


router = APIRouter(
    prefix="/feedback",
    tags=["feedback"],
    # dependencies=[Depends(get_token_header)], # Add dependencies if needed later
    responses={404: {"description": "Not found"}},
)

@router.post("/", status_code=201, response_model=Feedback)
async def submit_feedback(
    page_url: HttpUrl = Form(...),
    rating: bool = Form(...), # True for thumbs up, False for thumbs down
    comments: Optional[str] = Form(None),
    screenshot: Optional[UploadFile] = File(None),
    # user: dict = Depends(get_current_user) # Uncomment to get user info if auth is added
):
    """
    Receives user feedback, stores metadata in DB, and uploads screenshot to S3.
    """
    screenshot_filename = None
    s3_upload_successful = False

    if screenshot:
        if not s3_client:
            raise HTTPException(status_code=501, detail="S3 storage is not configured or available.")
        if not config.s3_bucket_name:
             raise HTTPException(status_code=501, detail="S3 bucket name not configured.")

        # Generate a unique filename (use as S3 object key)
        _, ext = os.path.splitext(screenshot.filename)
        allowed_extensions = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
        if ext.lower() not in allowed_extensions:
            raise HTTPException(status_code=400, detail=f"Invalid file type. Allowed types: {', '.join(allowed_extensions)}")
            
        screenshot_filename = f"{uuid.uuid4()}{ext}" # This is the S3 object key
        
        try:
            contents = await screenshot.read()
            # Consider adding file size limit check here before reading
            
            s3_client.put_object(
                Bucket=config.s3_bucket_name,
                Key=screenshot_filename, 
                Body=contents,
                ContentType=screenshot.content_type # Use content type from upload
            )
            s3_upload_successful = True
            logger.info(f"Successfully uploaded screenshot to S3: {config.s3_bucket_name}/{screenshot_filename}")
        except ClientError as e:
            logger.error(f"Failed to upload screenshot {screenshot_filename} to S3: {e}")
            screenshot_filename = None # Ensure filename is None if upload fails
            raise HTTPException(status_code=500, detail="Failed to upload screenshot file to S3.")
        except Exception as e:
            logger.error(f"An unexpected error occurred during S3 upload: {e}")
            screenshot_filename = None
            raise HTTPException(status_code=500, detail="An unexpected error occurred during file upload.")
        finally:
             if screenshot: # Ensure screenshot object exists before closing
                 await screenshot.close()

    # Create DB entry (even if no screenshot)
    feedback_entry = Feedback(
        page_url=page_url,
        rating=rating,
        comments=comments,
        screenshot_filename=screenshot_filename, # Store S3 object key
        # user_identifier=user.get("sub") # Get user identifier if auth is enabled
    )

    try:
        await engine.save(feedback_entry)
        logger.info(f"Saved feedback: {feedback_entry.id}")
    except Exception as e:
        logger.error(f"Failed to save feedback to database: {e}")
        # If DB save fails *after* successful S3 upload, attempt to delete the orphaned S3 object
        if s3_upload_successful and screenshot_filename and s3_client:
             try:
                 s3_client.delete_object(Bucket=config.s3_bucket_name, Key=screenshot_filename)
                 logger.info(f"Removed orphaned S3 object due to DB error: {screenshot_filename}")
             except ClientError as s3_err:
                 logger.error(f"Error removing orphaned S3 object {screenshot_filename}: {s3_err}")
        raise HTTPException(status_code=500, detail="Failed to store feedback metadata.")

    return feedback_entry


@router.get("/", response_model=List[Feedback])
async def get_feedback(
    skip: int = Query(0, ge=0, description="Number of records to skip for pagination"),
    limit: int = Query(10, ge=1, le=100, description="Maximum number of records to return"),
    # user: dict = Depends(get_current_user) # Optional: Filter by user?
):
    """
    Retrieves a list of feedback entries with pagination.
    """
    try:
        feedback_list = await engine.find(
            Feedback, 
            skip=skip, 
            limit=limit, 
            sort=Feedback.created_at.desc() # Sort by newest first
        )
        logger.info(f"Retrieved {len(feedback_list)} feedback entries (skip={skip}, limit={limit})")
        return feedback_list
    except Exception as e:
        logger.error(f"Failed to retrieve feedback from database: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve feedback.")


@router.get("/screenshots/{filename}")
async def get_screenshot(
    filename: str
):
    """
    Generates a pre-signed URL for accessing an S3 screenshot object 
    and returns a redirect to it.
    Includes basic path traversal checks on the filename (S3 key).
    """
    if not s3_client:
        raise HTTPException(status_code=501, detail="S3 storage is not configured or available.")
    if not config.s3_bucket_name:
             raise HTTPException(status_code=501, detail="S3 bucket name not configured.")

    # Basic security check: Ensure filename (S3 key) is safe
    if "/" in filename or ".." in filename:
        logger.warning(f"Attempted unsafe S3 key access: {filename}")
        raise HTTPException(status_code=404, detail="File not found")

    # Check if object exists (optional, but good practice before generating URL)
    try:
        s3_client.head_object(Bucket=config.s3_bucket_name, Key=filename)
    except ClientError as e:
        if e.response['Error']['Code'] == '404':
            logger.error(f"S3 object not found: {config.s3_bucket_name}/{filename}")
            raise HTTPException(status_code=404, detail="File not found")
        else:
            logger.error(f"Error checking S3 object existence {filename}: {e}")
            raise HTTPException(status_code=500, detail="Error accessing file storage.")
    except Exception as e:
            logger.error(f"Unexpected error checking S3 object existence {filename}: {e}")
            raise HTTPException(status_code=500, detail="Error accessing file storage.")

    # Generate pre-signed URL
    try:
        presigned_url = s3_client.generate_presigned_url(
            'get_object',
            Params={'Bucket': config.s3_bucket_name, 'Key': filename},
            ExpiresIn=3600 # URL valid for 1 hour
        )
        logger.debug(f"Generated pre-signed URL for: {filename}")
        return RedirectResponse(url=presigned_url)
    except ClientError as e:
        logger.error(f"Failed to generate pre-signed URL for {filename}: {e}")
        raise HTTPException(status_code=500, detail="Could not generate file access URL.")
    except Exception as e:
        logger.error(f"Unexpected error generating pre-signed URL for {filename}: {e}")
        raise HTTPException(status_code=500, detail="Could not generate file access URL.") 