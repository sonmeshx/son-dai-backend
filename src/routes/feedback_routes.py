import sys
sys.dont_write_bytecode = True

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Query
from pydantic import HttpUrl
from typing import Optional, List, Dict, Any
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
from services.zendesk_service import zendesk_service
from services.postgres_service import postgres_service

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

@router.post("/")
async def submit_feedback(
    page_url: HttpUrl = Form(...),
    rating: bool = Form(...), # True for thumbs up, False for thumbs down
    comments: str = Form(...),
    screenshot: Optional[UploadFile] = File(None),
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user)
):
    """
    Submit feedback directly to Zendesk without local storage.
    """
    try:
        # Prepare ticket data
        subject = f"Feedback: {'👍' if rating else '👎'}"
        
        # Build description with all available information
        description = f"""
Feedback: {comments}
Page URL: {page_url}
Rating: {'👍' if rating else '👎'}
"""
        if current_user:
            description += f"\nUser Information:"
            description += f"\n- User ID: {current_user.get('sub')}"
            
            # Get user details from database using string user ID
            try:
                user_id = current_user.get('sub')
                user_details = await postgres_service.get_user_details(user_id)
                
                if user_details:
                    if user_details.get('email'):
                        description += f"\n- Email: {user_details.get('email')}"
                    if user_details.get('first_name') or user_details.get('last_name'):
                        name = f"{user_details.get('first_name', '')} {user_details.get('last_name', '')}".strip()
                        if name:
                            description += f"\n- Name: {name}"
                    
                    # Get organization details
                    organizations = await postgres_service.get_organizations_for_user(user_id)
                    if organizations and len(organizations) > 0:
                        description += f"\n- Organization ID: {organizations[0]['id']}"
                        description += f"\n- Organization Name: {organizations[0]['name']}"
            except Exception as e:
                logger.error(f"Error retrieving user details from database: {e}")

        # Create Zendesk ticket with screenshot if provided
        attachments = [screenshot] if screenshot else None
        
        # Get requester details from database
        requester_email = None
        requester_name = None
        if current_user:
            try:
                user_id = current_user.get('sub')
                user_details = await postgres_service.get_user_details(user_id)
                if user_details:
                    requester_email = user_details.get('email')
                    if user_details.get('first_name') or user_details.get('last_name'):
                        requester_name = f"{user_details.get('first_name', '')} {user_details.get('last_name', '')}".strip()
            except Exception as e:
                logger.error(f"Error retrieving requester details: {e}")
        
        ticket = await zendesk_service.create_ticket(
            subject=subject,
            description=description,
            requester_email=requester_email,
            requester_name=requester_name,
            priority="normal",
            tags=["feedback", "thumbs_up" if rating else "thumbs_down"],
            custom_fields={
                "page_url": str(page_url),
                "rating": "positive" if rating else "negative",
                "user_id": str(current_user.get('sub')) if current_user else None,
                "organization_id": str(organizations[0]['id']) if current_user and 'organizations' in locals() and organizations and len(organizations) > 0 else None
            },
            attachments=attachments
        )

        if not ticket:
            logger.error("Failed to create Zendesk ticket")
            raise HTTPException(status_code=500, detail="Failed to create support ticket")

        return {"message": "Feedback submitted successfully", "ticket_id": ticket["id"]}

    except Exception as e:
        logger.error(f"Error submitting feedback: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to submit feedback")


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