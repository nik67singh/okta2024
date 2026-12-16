import os
import sys
from enum import Enum
from typing import Dict, Any, Tuple, List, Optional, Union

# Third-party imports
from openai import OpenAI
from openai import OpenAIError
import boto3
from botocore.exceptions import ClientError
import base64

# Ensure the parent directory is in the system path
current_dir = os.path.dirname(os.path.abspath(''))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.append(parent_dir)
if current_dir not in sys.path:
    sys.path.append(current_dir)

# Internal imports
from commons.secret import AwsSecret
from src.utils.logger_util import LoggerUtil

# Constants
SECRET_STRING = 'SecretString'
region = os.environ.get('AWS_REGION', 'us-west-2')  # Default to us-west-2 if not specified

# Get logger for this module
logger = LoggerUtil.get_logger(__name__)

is_local = os.getenv("IS_LOCAL", "false").lower() == "true"


class ModelProvider(Enum):
    """Enum representing supported model providers."""
    OPENAI = "openai"
    BEDROCK = "bedrock"
    GEMINI = "gemini"  # Ready for future implementation
    UNKNOWN = "unknown"


class ManageLLM:
    """
    A class to manage Large Language Model interactions across multiple providers.
    
    Currently, supports:
    - OpenAI models
    - AWS Bedrock models
    
    Designed for easy extension to future providers like Google Gemini.
    """

    # Model prefix mappings to identify provider
    MODEL_PREFIXES = {
        "gpt": ModelProvider.OPENAI,
        "us.anthropic.claude": ModelProvider.BEDROCK,
        "anthropic.claude": ModelProvider.BEDROCK,
        "cohere": ModelProvider.BEDROCK,
        "gemini": ModelProvider.GEMINI
    }

    def __init__(self, boto_client=None):
        """
        Initialize the LLM manager.
        
        Args:
            boto3_session: Optional boto3 session for AWS services
        """
        self.boto3_session = boto_client
        self.openai_client = None
        self.bedrock_client = None
        self.logger = logger
        self.query = None
        self.chat_history = []
        self.image = None
        self.file = None

    def identify_provider(self, model_name: str) -> ModelProvider:
        """
        Identify the provider based on model name.
        
        Args:
            model_name: Name of the model
            
        Returns:
            ModelProvider: The identified provider enum
        """
        for prefix, provider in self.MODEL_PREFIXES.items():
            if model_name.startswith(prefix):
                return provider
            
        # If no prefix matches, return UNKNOWN
        return ModelProvider.UNKNOWN

    def get_openai_client(self) -> OpenAI:
        """
        Get or initialize an OpenAI client.
        
        Returns:
            OpenAI: Configured OpenAI client
        """
        if not self.openai_client:
            try:
                if not is_local:
                    api_key = AwsSecret.get_secret(os.environ['SECRET_NAME'])
                    os.environ["OPENAI_API_KEY"] = api_key[SECRET_STRING]
                self.openai_client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
                self.logger.debug("OpenAI client initialized")
            except Exception as e:
                self.logger.error(f"Failed to initialize OpenAI client: {str(e)}")
                raise
                
        return self.openai_client

    def get_bedrock_client(self):
        """
        Get or initialize an AWS Bedrock client.
        
        Returns:
            boto3.client: Configured Bedrock client
        """
        if not self.bedrock_client:
            try:
                if not self.boto3_session:
                    self.bedrock_client = boto3.client('bedrock-runtime', region_name=region)
                else:
                    self.bedrock_client = self.boto3_session.client('bedrock-runtime', region_name=region)
                self.logger.debug("Bedrock client initialized")
            except Exception as e:
                self.logger.error(f"Failed to initialize Bedrock client: {str(e)}")
                raise
                
        return self.bedrock_client

    def invoke_llm(self, llm_config: Dict[str, Any], prompt: str, human_input: str, context: str, chat_history: List,
                   image: Optional[str] = None, file: Optional[str] = None) -> Tuple[str, Dict]:
        """
        Invoke an LLM using the specified configuration.
        
        Args:
            llm_config: Configuration for the LLM
            prompt: The prompt to send to the LLM as system user
            human_input: Original user input
            context: Additional context
            chat_history: Previous conversation history
            image: Optional base64-encoded image
            file: Optional base64-encoded file
        Returns:
            Tuple[str, Dict]: The model's answer and token usage information
        """
        self.query = human_input
        self.chat_history = chat_history

        if context != "":
            prompt = prompt + " context : " + context

        self.image = image
        # Validate config and get model provider
        model, provider = self._validate_and_identify_model(llm_config)
        
        # Call provider-specific implementation
        try:
            if provider == ModelProvider.OPENAI:
                return self._invoke_openai(model, prompt, llm_config)
            elif provider == ModelProvider.BEDROCK:
                return self._invoke_bedrock(model, prompt, llm_config)
            elif provider == ModelProvider.GEMINI:
                return self._invoke_gemini(model, prompt, llm_config)
            else:
                error_msg = f"Unsupported model provider for model: {model}"
                self.logger.error(error_msg)
                raise ValueError(error_msg)
        except Exception as e:
            self.logger.error(f"Error invoking {provider.value} model '{model}': {str(e)}")
            raise

    def _validate_and_identify_model(self, llm_config: Dict[str, Any]) -> Tuple[str, ModelProvider]:
        """
        Validate the LLM configuration and identify the model provider.
        
        Args:
            llm_config: Configuration for the LLM
            
        Returns:
            Tuple[str, ModelProvider]: The model name and provider
        """
        model = llm_config.get("model")
        if not model:
            error_msg = "Model name not specified in LLM configuration"
            self.logger.error(error_msg)
            raise ValueError(error_msg)
        
        # Identify the provider
        provider = self.identify_provider(model)
        self.logger.info(f"Using {provider.value} provider with model {model}")
        
        return model, provider

    def _invoke_openai(self, model: str, prompt: str, config: Dict[str, Any]) -> Tuple[str, Dict]:
        """
        Invoke an OpenAI model.
        
        Args:
            model: Model name
            prompt: The prompt to send
            config: Model configuration
            
        Returns:
            Tuple[str, Dict]: The model's answer and token usage
        """
        # Get client and prepare request
        client = self.get_openai_client()
            
        request_params = self._prepare_openai_request(model, prompt, config)

        try:
            self.logger.debug(f"Invoking OpenAI model: {model}")
            response = client.chat.completions.create(**request_params)

            # Process response
            return self._process_openai_response(response)
            
        except OpenAIError as e:
            error_msg = f"OpenAI API failed: Can't invoke '{model}'. Reason: {str(e)}"
            self.logger.error(error_msg)
            raise RuntimeError(error_msg)

    def _openai_user_payload(self, query: str, last_message: Optional = 0) -> Dict[str, Any]:
        """
        Prepare user payload for OpenAI API.

        Args:
            query: User query

        Returns:
            Dict[str, Any]: Payload for OpenAI API
        """

        # Process image if provided and its last message
        if self.image is not None and last_message == 1:
            return {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": query},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{self.image}",
                            },
                        },
                    ],
                }

        return {
            "role": "user",
            "content": query
        }

    def _openai_system_payload(self, prompt: str) -> Dict[str, Any]:
        """
        Prepare system payload for OpenAI API.

        Args:
            prompt: System prompt

        Returns:
            Dict[str, Any]: Payload for OpenAI API
        """
        return {
            "role": "system",
            "content": prompt
        }

    def _openai_assistant_payload(self, response: str) -> Dict[str, Any]:
        """
        Prepare assistant payload for OpenAI API.

        Args:
            response: Assistant response

        Returns:
            Dict[str, Any]: Payload for OpenAI API
        """
        return {
            "role": "assistant",
            "content": response
        }

    def _openai_format_chat_history(self, chat_history: List[Tuple[str, str]]) -> List[Dict[str, Any]]:
        """
        Convert chat history to OpenAI format.

        Args:
            chat_history: List of tuples containing user and assistant messages

        Returns:
            List[Dict[str, Any]]: Formatted chat history for OpenAI API
        """
        if not chat_history:
            return []
        formatted_history = []
        for user_msg, assistant_msg in chat_history:
            formatted_history.append(self._openai_user_payload(user_msg))
            formatted_history.append(self._openai_assistant_payload(assistant_msg))
        return formatted_history

    def _prepare_openai_request(self, model: str, prompt: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Prepare request parameters for OpenAI API call.
        
        Args:
            model: Model name
            prompt: The prompt text
            config: Model configuration
            
        Returns:
            Dict[str, Any]: Request parameters
        """
        temperature = float(config.get("temperature", 0.7))
        max_tokens = int(config.get("max_tokens", 1000))

        # Prepare conversation history
        conversation = self._openai_format_chat_history(self.chat_history)
        # Add user query to conversation
        conversation.append(self._openai_user_payload(self.query))
        # Add system prompt if provided
        conversation.insert(0, self._openai_system_payload(prompt))

        return {
            "model": model,
            "messages": conversation,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "n": 1,
            "stop": None
        }

    def _process_openai_response(self, response) -> Tuple[str, Dict]:
        """
        Process OpenAI API response.
        
        Args:
            response: Response from OpenAI API
        Returns:
            Tuple[str, Dict]: The answer text and token usage
        """
        answer = response.choices[0].message.content
        token_usage = {}
        
        # Capture token usage if available
        if hasattr(response, 'usage'):
            token_usage = response.usage
            self.logger.debug(f"Token usage: {token_usage}")
            
        return answer, token_usage

    def _bedrock_user_payload(self, query: str, last_message: Optional[int] = 0) -> Dict[str, Any]:
        """
        Prepare user payload for Bedrock API.

        Args:
            query: User query

        Returns:
            Dict[str, Any]: Payload for Bedrock API
        """
        # Process image if provided and its last message
        if self.image is not None and last_message == 1:
            return {
                    "role": "user",
                    "content": [
                        {
                            "image": {
                                "format": "jpeg",
                                "source": {
                                    "bytes": base64.b64decode(self.image),
                                }
                            }
                        },
                        {
                            "text": query
                        }
                    ]
            }


        return {
            "role": "user",
            "content": [
                {
                    "text": query
                }
            ]
        }

    def _bedrock_assistant_payload(self, response: str) -> Dict[str, Any]:
        """
        Prepare assistant payload for Bedrock API.

        Args:
            response: Assistant response

        Returns:
            Dict[str, Any]: Payload for Bedrock API
        """
        return {
            "role": "assistant",
            "content": [
                {
                    "text": response
                }
            ]
        }

    def _bedrock_format_chat_history(self, chat_history: List[Tuple[str, str]]) -> List[Dict[str, Any]]:
        """
        Convert chat history to Bedrock format.

        Args:
            chat_history: List of tuples containing user and assistant messages

        Returns:
            List[Dict[str, Any]]: Formatted chat history for Bedrock API
        """
        if not chat_history:
            return []
        formatted_history = []
        for user_msg, assistant_msg in chat_history:
            formatted_history.append(self._bedrock_user_payload(user_msg))
            formatted_history.append(self._bedrock_assistant_payload(assistant_msg))
        return formatted_history

    def _invoke_bedrock(self, model: str, prompt: str, config: Dict[str, Any]) -> Tuple[str, Dict]:
        """
        Invoke an AWS Bedrock model.
        
        Args:
            model: Model name
            prompt: The prompt to send
            config: Model configuration
            
        Returns:
            Tuple[str, Dict]: The model's answer and token usage
        """
        # Get client
        client = self.get_bedrock_client()

        try:
            self.logger.debug(f"Invoking Bedrock model: {model}")

            # Build request
            request = self._prepare_bedrock_request(model, prompt, config)
            # Make API call
            response = client.converse(**request)
            # Process response
            return self._process_bedrock_response(response)
        
        except (ClientError, Exception) as e:
            error_msg = f"Bedrock API: Can't invoke '{model}'. Reason: {str(e)}"
            self.logger.error(error_msg)
            raise RuntimeError(error_msg)

    def _prepare_bedrock_request(self, model: str, prompt: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Prepare request parameters for Bedrock API call.
        Args:
            model: Model name
            prompt: The prompt text
            config: Model configuration
        Returns:
            Dict[str, Any]: Request parameters for Bedrock API
        """
        temperature = float(config.get("temperature", 0.7))
        max_tokens = int(config.get("max_tokens", 1000))
        conversation = self._bedrock_format_chat_history(self.chat_history)

        conversation.append(self._bedrock_user_payload(self.query, last_message=1))
        return {
                "modelId": model,
                "system": [{"text": prompt}],
                "messages": conversation,
                "inferenceConfig": {
                    "maxTokens": max_tokens,
                    "temperature": temperature
                }
            }

    def _process_bedrock_response(self, response: Dict[str, Any]) -> Tuple[str, Dict]:
        """
        Process Bedrock API response.
        
        Args:
            response: Response from Bedrock API
            
        Returns:
            Tuple[str, Dict]: The answer text and token usage
        """
        answer = response["output"]["message"]["content"][0]["text"]

        # Extract token usage
        token_usage = response.get("usage", {})
        self.logger.debug(f"Token usage: {token_usage}")
        
        return answer, token_usage

    def _invoke_gemini(self, model: str, prompt: str, config: Dict[str, Any]) -> Tuple[str, Dict]:
        """
        Invoke a Google Gemini model (placeholder for future implementation).

        Args:
            model: Model name
            prompt: The prompt to send
            config: Model configuration

        Returns:
            Tuple[str, Dict]: The model's answer and token usage
        """
        # This is a placeholder for future implementation
        error_msg = "Gemini models are not yet implemented"
        self.logger.error(error_msg)
        raise NotImplementedError(error_msg)

    def rerank_documents(self, rerank_requests: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Rerank documents using Bedrock's reranking capability.
        
        Args:
            rerank_requests: The reranking request parameters
            
        Returns:
            List[Dict[str, Any]]: Reranked document results
        """
        try:
            bedrock_agent_runtime = None
            if not self.boto3_session:
                bedrock_agent_runtime = boto3.client('bedrock-agent-runtime')
            else:
                bedrock_agent_runtime = self.boto3_session.client('bedrock-agent-runtime')
            self.logger.debug("Executing document reranking")
            
            rerank_response = bedrock_agent_runtime.rerank(**rerank_requests)
            reranked_docs = rerank_response['results']
            
            self.logger.info(f"Reranking complete, processed {len(reranked_docs)} documents")
            return reranked_docs
            
        except Exception as e:
            self.logger.error(f"Error in document reranking: {str(e)}")
            raise RuntimeError(f"Document reranking failed: {str(e)}")
