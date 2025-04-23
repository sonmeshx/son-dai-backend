import sys
sys.dont_write_bytecode = True

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Query
from pydantic import HttpUrl # Removed BaseModel as it's not directly used here
from typing import Optional, List
import logging
import os
import uuid # For generating screenshot filenames
from models.feedback import Feedback # Import the model
from async_mongo_client import engine # Import the engine
from auth import get_current_user
from fastapi.responses import FileResponse # Import FileResponse
# Configure logging
logger = logging.getLogger(__name__)

# Define upload directory (consider making this configurable)
UPLOAD_DIRECTORY = "uploads/feedback_screenshots"
os.makedirs(UPLOAD_DIRECTORY, exist_ok=True)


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
    user: dict = Depends(get_current_user) # Uncomment to get user info if auth is added
):
    """
    Receives user feedback about a specific page and stores it.
    Optionally accepts a screenshot file.
    """
    screenshot_filename = None
    if screenshot:
        # Generate a unique filename
        _, ext = os.path.splitext(screenshot.filename)
        # Basic check for common image extensions (can be expanded)
        allowed_extensions = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
        if ext.lower() not in allowed_extensions:
            raise HTTPException(status_code=400, detail=f"Invalid file type. Allowed types: {', '.join(allowed_extensions)}")
            
        screenshot_filename = f"{uuid.uuid4()}{ext}"
        file_location = os.path.join(UPLOAD_DIRECTORY, screenshot_filename)
        
        try:
            contents = await screenshot.read()
            # Consider adding file size limit check here
            with open(file_location, "wb") as f:
                f.write(contents)
            logger.info(f"Saved screenshot: {screenshot_filename} to {file_location}")
        except Exception as e:
            logger.error(f"Failed to save screenshot {screenshot.filename}: {e}")
            screenshot_filename = None # Ensure filename is None if save fails
            # Raise internal server error, as saving failed unexpectedly
            raise HTTPException(status_code=500, detail="Failed to save screenshot file.")
        finally:
             if screenshot: # Ensure screenshot object exists before closing
                 await screenshot.close()

    feedback_entry = Feedback(
        page_url=page_url,
        rating=rating,
        comments=comments,
        screenshot_filename=screenshot_filename,
        user_identifier=user.get("sub") # Get user identifier if auth is enabled
    )

    try:
        await engine.save(feedback_entry)
        logger.info(f"Saved feedback: {feedback_entry.id}")
    except Exception as e:
        logger.error(f"Failed to save feedback to database: {e}")
        # If save fails after screenshot was saved, remove the orphaned file
        if screenshot_filename:
             try:
                 os.remove(os.path.join(UPLOAD_DIRECTORY, screenshot_filename))
                 logger.info(f"Removed orphaned screenshot file due to DB error: {screenshot_filename}")
             except OSError as rm_err:
                 logger.error(f"Error removing orphaned screenshot file {screenshot_filename}: {rm_err}")
        raise HTTPException(status_code=500, detail="Failed to store feedback.")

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
        # Add sorting by creation date descending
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
    Retrieves a specific screenshot file by its filename.
    Includes basic path traversal checks.
    """
    # Basic security check: Ensure filename is just a filename
    # Disallow path components like '/' or '..'
    if "/" in filename or ".." in filename:
        logger.warning(f"Attempted path traversal for screenshot: {filename}")
        raise HTTPException(status_code=404, detail="File not found")

    file_location = os.path.join(UPLOAD_DIRECTORY, filename)
    logger.debug(f"Attempting to serve screenshot: {file_location}")

    if not os.path.isfile(file_location):
        logger.error(f"Screenshot file not found: {file_location}")
        raise HTTPException(status_code=404, detail="File not found")

    # Determine media type from filename extension, default if unknown
    # This could be made more robust if needed
    media_type = None
    if filename.lower().endswith('.png'):
        media_type = 'image/png'
    elif filename.lower().endswith(('.jpg', '.jpeg')):
        media_type = 'image/jpeg'
    elif filename.lower().endswith('.gif'):
        media_type = 'image/gif'
    elif filename.lower().endswith('.webp'):
        media_type = 'image/webp'
    # Add other types as needed

    return FileResponse(file_location, media_type=media_type) 