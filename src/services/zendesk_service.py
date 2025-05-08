from typing import Optional, Dict, Any, List
import httpx
from config import config
import logging
import base64
from fastapi import UploadFile

logger = logging.getLogger(__name__)

class ZendeskService:
    def __init__(self):
        self.base_url = config.ZENDESK_BASE_URL
        self.api_token = config.ZENDESK_API_TOKEN
        self.email = config.ZENDESK_EMAIL
        
        # Create auth string in format "email/token:apiToken" and base64 encode it
        auth_str = f"{self.email}/token:{self.api_token}"
        encoded_auth = base64.b64encode(auth_str.encode()).decode()
        
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Basic {encoded_auth}"
        }

    async def upload_file(self, file: UploadFile) -> Optional[str]:
        """
        Upload a file to Zendesk and get an upload token
        
        Args:
            file: The file to upload
            
        Returns:
            Upload token if successful, None if failed
        """
        try:
            # Read file contents
            contents = await file.read()
            
            # Make upload request with raw file content
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/api/v2/uploads.json?filename={file.filename}",
                    headers={
                        "Authorization": self.headers["Authorization"],
                        "Content-Type": file.content_type
                    },
                    content=contents
                )
                response.raise_for_status()
                
                result = response.json()
                logger.info(f"Uploaded file to Zendesk: {file.filename}")
                return result["upload"]["token"]

        except Exception as e:
            logger.error(f"Error uploading file to Zendesk: {str(e)}")
            if hasattr(e, 'response') and e.response is not None:
                logger.error(f"Response content: {e.response.text}")
            return None

    async def create_ticket(
        self,
        subject: str,
        description: str,
        requester_email: Optional[str] = None,
        requester_name: Optional[str] = None,
        priority: str = "normal",
        tags: Optional[list[str]] = None,
        custom_fields: Optional[Dict[str, Any]] = None,
        attachments: Optional[List[UploadFile]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Create a Zendesk ticket
        
        Args:
            subject: Ticket subject
            description: Ticket description
            requester_email: Email of the requester (optional)
            requester_name: Name of the requester (optional)
            priority: Ticket priority (low, normal, high, urgent)
            tags: List of tags to add to the ticket
            custom_fields: Dictionary of custom field IDs and values
            attachments: List of files to attach to the ticket
            
        Returns:
            Created ticket data or None if creation failed
        """
        try:
            # Upload any attachments first
            upload_tokens = []
            if attachments:
                for file in attachments:
                    token = await self.upload_file(file)
                    if token:
                        upload_tokens.append(token)
                    else:
                        logger.warning(f"Failed to upload file: {file.filename}")

            # Prepare ticket data
            ticket_data = {
                "ticket": {
                    "subject": subject,
                    "comment": {
                        "body": description,
                    },
                    "priority": priority,
                }
            }

            # Add upload tokens to comment if any
            if upload_tokens:
                ticket_data["ticket"]["comment"]["uploads"] = upload_tokens

            # Add requester info if provided
            if requester_email or requester_name:
                ticket_data["ticket"]["requester"] = {}
                if requester_email:
                    ticket_data["ticket"]["requester"]["email"] = requester_email
                if requester_name:
                    ticket_data["ticket"]["requester"]["name"] = requester_name

            # Add tags if provided
            if tags:
                ticket_data["ticket"]["tags"] = tags

            # Add custom fields if provided
            if custom_fields:
                ticket_data["ticket"]["custom_fields"] = [
                    {"id": field_id, "value": value}
                    for field_id, value in custom_fields.items()
                ]

            # Make API request
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/api/v2/tickets.json",
                    headers=self.headers,
                    json=ticket_data
                )
                response.raise_for_status()
                
                result = response.json()
                logger.info(f"Created Zendesk ticket: {result['ticket']['id']}")
                return result["ticket"]

        except Exception as e:
            logger.error(f"Error creating Zendesk ticket: {str(e)}")
            return None

# Create singleton instance
zendesk_service = ZendeskService() 