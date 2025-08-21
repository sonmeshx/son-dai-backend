import requests
import json
import os
import logging
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from config import config

# Set up logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class LLMRequestError(Exception):
    """Exception raised when an LLM request fails"""

    def __init__(self, message, response_body=None):
        self.message = message
        self.response_body = response_body
        super().__init__(self.message)

    def __str__(self):
        if self.response_body:
            return f"{self.message} - Response: {self.response_body}"
        return self.message


class LLMProvider(ABC):
    """Abstract base class for LLM providers"""

    @abstractmethod
    def generate_response(self, messages: List[Dict[str, str]]) -> str:
        """
        Generate a response from the LLM based on the provided messages

        Args:
            messages: List of message dictionaries with 'role' and 'content' keys

        Returns:
            The generated response text

        Raises:
            LLMRequestError: If the request to the LLM fails
        """
        pass

    @abstractmethod
    def reset(self):
        """Reset any stateful information in the provider"""
        pass


class OllamaProvider(LLMProvider):
    """Ollama LLM provider implementation"""

    def __init__(self, model_name: str = None, api_url: str = None):
        """
        Initialize the Ollama provider

        Args:
            model_name: Name of the Ollama model to use (default: from config)
            api_url: URL of the Ollama API (default: from config)
        """
        self.model_name = model_name or config.ollama_model_name
        self.api_url = api_url or config.ollama_api_url
        logger.info(f"Initializing OllamaProvider with model: {self.model_name}")
        logger.info(f"API URL: {self.api_url}")

    def generate_response(self, messages: List[Dict[str, str]]) -> str:
        """
        Generate a response from Ollama based on the provided messages

        Args:
            messages: List of message dictionaries with 'role' and 'content' keys

        Returns:
            The generated response text

        Raises:
            LLMRequestError: If the request to Ollama fails
        """
        logger.info(f"Generating response from Ollama with {len(messages)} messages")

        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": False,
            "temperature": 0.1,
        }

        try:
            logger.info(f"Sending request to Ollama API: {self.api_url}/chat")
            response = requests.post(f"{self.api_url}/chat", json=payload)

            # Try to get response body even if status code indicates failure
            response_body = None
            try:
                response_body = response.json()
            except:
                response_body = response.text[:500] if response.text else None

            # Raise for status after capturing the response body
            response.raise_for_status()

            logger.info("Received response from Ollama API")
            content = response.json().get("message", {}).get("content", "")
            if not content:
                raise LLMRequestError(
                    "Empty response from Ollama API", response_body=response_body
                )
            return content
        except requests.exceptions.RequestException as e:
            # Get response body if available
            response_body = None
            if hasattr(e, "response") and e.response:
                try:
                    response_body = e.response.json()
                except:
                    response_body = e.response.text[:500] if e.response.text else None

            error_msg = f"Error calling Ollama API: {e}"
            logger.error(f"{error_msg}, Response body: {response_body}")
            raise LLMRequestError(error_msg, response_body=response_body)

    def reset(self):
        """Reset any stateful information in the provider"""
        # Ollama doesn't maintain state between requests, so nothing to reset
        logger.info("Resetting Ollama provider (no-op)")
        pass


class AnthropicProvider(LLMProvider):
    """Anthropic Claude LLM provider implementation"""

    def __init__(self, api_key: str = None, model_name: str = None):
        """
        Initialize the Anthropic provider

        Args:
            api_key: Anthropic API key (default: from environment variable)
            model_name: Name of the Anthropic model to use (default: claude-3-sonnet-20240229)
        """
        self.api_key = api_key or config.anthropic_api_key
        if not self.api_key:
            raise ValueError(
                "Anthropic API key is required. Set ANTHROPIC_API_KEY environment variable."
            )
        self.model_name = model_name or config.anthropic_model_name
        self.api_url = "https://api.anthropic.com/v1/messages"
        logger.info(f"Initializing AnthropicProvider with model: {self.model_name}")

    def generate_response(self, messages: List[Dict[str, str]]) -> tuple[str, int]:
        """
        Generate a response from Anthropic Claude based on the provided messages

        Args:
            messages: List of message dictionaries with 'role' and 'content' keys

        Returns:
            Tuple containing:
                - The generated response text
                - Total token usage (input + output tokens)

        Raises:
            LLMRequestError: If the request to Anthropic fails
        """
        logger.info(f"Generating response from Anthropic with {len(messages)} messages")

        # Convert messages to Anthropic format
        anthropic_messages = []
        system_prompt = None

        for message in messages:
            role = message["role"]
            content = message["content"]

            if role == "system":
                system_prompt = content
            elif role == "user":
                anthropic_messages.append({"role": "user", "content": content})
            elif role == "assistant":
                anthropic_messages.append({"role": "assistant", "content": content})

        payload = {
            "model": self.model_name,
            "messages": anthropic_messages,
            "temperature": 0.1,
            "max_tokens": 4000,
        }

        if system_prompt:
            payload["system"] = system_prompt

        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }

        try:
            # Log request details for debugging (redact API key)
            safe_headers = headers.copy()
            if "x-api-key" in safe_headers:
                safe_headers["x-api-key"] = (
                    f"{safe_headers['x-api-key'][:5]}...{safe_headers['x-api-key'][-5:]}"
                    if len(safe_headers["x-api-key"]) > 10
                    else "***"
                )

            logger.info(f"Request URL: {self.api_url}")
            logger.info(f"Request headers: {safe_headers}")
            logger.info(
                f"Request payload: {json.dumps({k: v for k, v in payload.items() if k != 'system'})}"
            )
            if "system" in payload:
                logger.info(f"System prompt length: {len(payload['system'])} chars")

            logger.info("Sending request to Anthropic API")
            # Add timeout to prevent hanging on slow responses (30 seconds)
            response = requests.post(
                self.api_url, headers=headers, json=payload, timeout=30
            )

            # Try to parse the response body
            response_body = None
            raw_content = response.text if response.text else None

            try:
                response_body = response.json()
                logger.info(f"Response body: {json.dumps(response_body)}")
            except json.JSONDecodeError:
                response_body = raw_content[:500] if raw_content else None
                logger.info(f"Non-JSON response: {response_body}")

            # Check for API error details in the response
            if not response.ok:
                error_type = (
                    response_body.get("error", {}).get("type")
                    if isinstance(response_body, dict)
                    else None
                )
                error_message = (
                    response_body.get("error", {}).get("message")
                    if isinstance(response_body, dict)
                    else None
                )

                detailed_error = (
                    f"Error type: {error_type}, Message: {error_message}"
                    if error_type
                    else str(response_body)
                )
                logger.error(
                    f"Anthropic API error ({response.status_code}): {detailed_error}"
                )

                # Log raw content if we couldn't parse the JSON
                if not isinstance(response_body, dict) and raw_content:
                    logger.error(f"Raw response content: {raw_content[:1000]}")

                raise LLMRequestError(
                    f"Anthropic API returned error {response.status_code}: {detailed_error}",
                    response_body=response_body,
                )

            # Raise for status after capturing the response body
            response.raise_for_status()

            logger.info("Received response from Anthropic API")

            # Extract response content and token usage safely
            content_array = response.json().get("content", [])
            if not content_array:
                # Check if this appears to be a refusal to answer based on other response attributes
                usage = response.json().get("usage", {})
                output_tokens = usage.get("output_tokens", 0)
                stop_reason = response.json().get("stop_reason", "")

                if output_tokens > 0 and stop_reason == "end_turn":
                    # This is likely Claude's refusal mechanism - it generated a small number of tokens
                    # but returned empty content (often happens with fabricated/incorrect information)
                    logger.warning(
                        "Claude returned empty content with non-zero output tokens - likely refusing to continue with fabricated information"
                    )
                    raise LLMRequestError(
                        "Claude refused to respond - likely due to detecting fabricated information",
                        response_body=response_body,
                    )
                else:
                    # Generic empty content error
                    logger.error("Empty content array in Anthropic response")
                    raise LLMRequestError(
                        "Empty content array from Anthropic API",
                        response_body=response_body,
                    )

            try:
                # Safely access the first item and the text field
                content = content_array[0].get("text", "")
                if not content:
                    raise LLMRequestError(
                        "Empty response from Anthropic API", response_body=response_body
                    )
            except (IndexError, AttributeError) as e:
                # Handle the case where the array is empty or the first item is not a dict
                logger.error(
                    f"Error accessing content: {str(e)}. Content array: {content_array}"
                )
                raise LLMRequestError(
                    f"Error extracting content: {str(e)}", response_body=response_body
                )

            # Get token usage from response
            usage = response.json().get("usage", {})
            input_tokens = usage.get("input_tokens", 0)
            output_tokens = usage.get("output_tokens", 0)
            total_tokens = input_tokens + output_tokens

            logger.info(
                f"Token usage - Input: {input_tokens}, Output: {output_tokens}, Total: {total_tokens}"
            )

            return content, total_tokens

        except requests.exceptions.RequestException as e:
            # Get response body if available
            response_body = None
            error_details = ""
            raw_content = None

            if hasattr(e, "response") and e.response:
                raw_content = e.response.text if e.response.text else None

                try:
                    response_body = e.response.json()
                    # Extract API error details if available
                    if isinstance(response_body, dict) and "error" in response_body:
                        error_type = response_body["error"].get("type")
                        error_message = response_body["error"].get("message")
                        error_details = (
                            f" - Error type: {error_type}, Message: {error_message}"
                        )
                except:
                    response_body = raw_content[:500] if raw_content else None

            error_msg = f"Error calling Anthropic API: {e}{error_details}"
            logger.error(f"{error_msg}, Response body: {response_body}")

            # Log raw content if available
            if raw_content and (
                response_body is None or not isinstance(response_body, dict)
            ):
                logger.error(f"Raw response content: {raw_content[:1000]}")

            raise LLMRequestError(error_msg, response_body=response_body)

    def reset(self):
        """Reset any stateful information in the provider"""
        # Anthropic doesn't maintain state between requests, so nothing to reset
        logger.info("Resetting Anthropic provider (no-op)")
        pass


# Factory function to create the appropriate LLM provider
def create_llm_provider(provider_type: str = "ollama") -> LLMProvider:
    """
    Create an LLM provider based on the specified type

    Args:
        provider_type: Type of LLM provider ('ollama' or 'anthropic')

    Returns:
        An instance of the specified LLM provider
    """
    logger.info(f"Creating LLM provider of type: {provider_type}")

    if provider_type.lower() == "ollama":
        return OllamaProvider()
    elif provider_type.lower() == "anthropic":
        return AnthropicProvider()
    else:
        raise ValueError(f"Unsupported LLM provider type: {provider_type}")
