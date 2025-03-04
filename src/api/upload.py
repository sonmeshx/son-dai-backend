from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from typing import List
from models.upload import CSVUpload
from services.upload import UploadService
from services.storage import StorageClient
from config import config

router = APIRouter(prefix="/api/uploads", tags=["uploads"])

# Dependency to get storage client
async def get_storage_client():
    client = StorageClient(config.storage_bucket_name)
    try:
        yield client
    finally:
        # Clean up if needed
        pass

# Dependency to get upload service
async def get_upload_service(
    storage_client: StorageClient = Depends(get_storage_client)
):
    return UploadService(storage_client)

@router.post("/", response_model=CSVUpload)
async def upload_csv(
    file: UploadFile = File(...),
    organization_id: str = None,  # TODO: Get from auth context
    user_id: str = None,  # TODO: Get from auth context
    upload_service: UploadService = Depends(get_upload_service)
):
    """
    Upload a CSV file
    
    Args:
        file: The CSV file to upload
        organization_id: ID of the organization (from auth context)
        user_id: ID of the user (from auth context)
        upload_service: Upload service instance
        
    Returns:
        CSVUpload object with metadata
    """
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="File must be a CSV")
    
    try:
        content = await file.read()
        upload = await upload_service.process_csv_upload(
            file_content=content,
            filename=file.filename,
            organization_id=organization_id,
            user_id=user_id
        )
        return upload
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/organization/{organization_id}", response_model=List[CSVUpload])
async def list_organization_uploads(
    organization_id: str,
    skip: int = 0,
    limit: int = 10,
    upload_service: UploadService = Depends(get_upload_service)
):
    """
    List uploads for an organization
    
    Args:
        organization_id: ID of the organization
        skip: Number of records to skip
        limit: Maximum number of records to return
        upload_service: Upload service instance
        
    Returns:
        List of CSVUpload objects
    """
    try:
        uploads = await upload_service.get_organization_uploads(
            organization_id=organization_id,
            skip=skip,
            limit=limit
        )
        return uploads
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{upload_id}", response_model=CSVUpload)
async def get_upload(
    upload_id: str,
    upload_service: UploadService = Depends(get_upload_service)
):
    """
    Get a specific upload by ID
    
    Args:
        upload_id: ID of the upload
        upload_service: Upload service instance
        
    Returns:
        CSVUpload object
    """
    try:
        upload = await upload_service.get_upload(upload_id)
        return upload
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{upload_id}")
async def delete_upload(
    upload_id: str,
    upload_service: UploadService = Depends(get_upload_service)
):
    """
    Delete an upload and its associated file
    
    Args:
        upload_id: ID of the upload to delete
        upload_service: Upload service instance
        
    Returns:
        Success message
    """
    try:
        success = await upload_service.delete_upload(upload_id)
        if not success:
            raise HTTPException(status_code=404, detail="Upload not found")
        return {"message": "Upload deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) 