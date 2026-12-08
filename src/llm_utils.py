"""
LLM utilities for PolicyRAG.
Handles loading configuration and making API calls to LLMs with fallback support.
"""
import os
import logging
import time
from typing import Optional, List, Dict, Any, Tuple
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

logger = logging.getLogger(__name__)

def get_provider_config(provider_name: str) -> Dict[str, Any]:
    """
    Get configuration for a specific provider.

    Args:
        provider_name: Name of the provider ('openrouter', 'nvidia', 'openai', 'anthropic')

    Returns:
        Dictionary with provider configuration
    """
    config = {
        "provider": None,
        "api_key": None,
        "api_base_url": None,
        "model_name": None,
    }

    if provider_name == "openrouter":
        api_key = os.getenv("OPENROUTER_API_KEY")
        base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
        model_name = os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")

        if api_key:
            config["provider"] = "openrouter"
            config["api_key"] = api_key
            config["api_base_url"] = base_url
            config["model_name"] = model_name
            logger.info("Loaded OpenRouter LLM configuration")

    elif provider_name == "nvidia":
        api_key = os.getenv("NVIDIA_NIM_API_KEY")
        base_url = os.getenv("NVIDIA_NIM_API_BASE_URL")
        model_name = os.getenv("NVIDIA_NIM_MODEL_NAME")

        if api_key and base_url and model_name:
            config["provider"] = "nvidia_nim"  # Keep internal name consistent
            config["api_key"] = api_key
            config["api_base_url"] = base_url
            config["model_name"] = model_name
            logger.info("Loaded NVIDIA NIM LLM configuration")

    elif provider_name == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
        base_url = os.getenv("OPENAI_API_BASE_URL", "https://api.openai.com/v1")
        model_name = os.getenv("OPENAI_MODEL_NAME", "gpt-4")

        if api_key:
            config["provider"] = "openai"
            config["api_key"] = api_key
            config["api_base_url"] = base_url
            config["model_name"] = model_name
            logger.info("Loaded OpenAI LLM configuration")

    elif provider_name == "anthropic":
        api_key = os.getenv("ANTHROPIC_API_KEY")
        model_name = os.getenv("ANTHROPIC_MODEL_NAME", "claude-3-5-sonnet-20241022")

        if api_key:
            config["provider"] = "anthropic"
            config["api_key"] = api_key
            config["model_name"] = model_name
            logger.info("Loaded Anthropic LLM configuration")

    return config

def get_llm_config() -> Dict[str, Any]:
    """
    Get LLM configuration from environment variables with primary/fallback support.

    Returns:
        Dictionary with LLM configuration for the active provider
    """
    # Get primary provider from environment
    primary_provider = os.getenv("LLM_PRIMARY_PROVIDER", "openrouter").lower()
    fallback_provider = os.getenv("LLM_FALLBACK_PROVIDER", "nvidia").lower()
    enable_fallback = os.getenv("LLM_ENABLE_FALLBACK", "true").lower() == "true"

    # Try primary provider first
    logger.info(f"Checking primary provider: {primary_provider}")
    primary_config = get_provider_config(primary_provider)

    if primary_config["provider"] is not None and primary_config["api_key"] is not None:
        logger.info(f"Using primary provider: {primary_provider}")
        return primary_config

    # Try fallback provider if enabled
    if enable_fallback:
        logger.info(f"Primary provider not available, checking fallback provider: {fallback_provider}")
        fallback_config = get_provider_config(fallback_provider)

        if fallback_config["provider"] is not None and fallback_config["api_key"] is not None:
            logger.info(f"Using fallback provider: {fallback_provider}")
            return fallback_config

    # No provider available
    logger.warning("No LLM API key found in environment variables for primary or fallback providers")
    return {
        "provider": None,
        "api_key": None,
        "api_base_url": None,
        "model_name": None,
    }

def is_llm_available() -> bool:
    """
    Check if LLM is configured and available (either primary or fallback).

    Returns:
        True if LLM is configured, False otherwise
    """
    config = get_llm_config()
    return config["provider"] is not None and config["api_key"] is not None

def call_llm_api_with_fallback(prompt: str, max_tokens: int = 500, temperature: float = 0.7) -> Tuple[Optional[str], Dict[str, Any]]:
    """
    Call the LLM API with fallback support.

    Args:
        prompt: The prompt to send to the LLM
        max_tokens: Maximum tokens to generate
        temperature: Sampling temperature (0.0 to 1.0)

    Returns:
        Tuple of (generated_text_or_none, provider_info_dict)
        provider_info_dict contains information about which provider/model was used
    """
    # Get primary provider from environment
    primary_provider = os.getenv("LLM_PRIMARY_PROVIDER", "openrouter").lower()
    fallback_provider = os.getenv("LLM_FALLBACK_PROVIDER", "nvidia").lower()
    enable_fallback = os.getenv("LLM_ENABLE_FALLBACK", "true").lower() == "true"

    provider_info = {
        "primary_provider": primary_provider,
        "fallback_provider": fallback_provider,
        "used_provider": None,
        "used_model": None,
        "fallback_used": False,
        "error": None
    }

    # Try primary provider first
    logger.info(f"Attempting to use primary provider: {primary_provider}")
    primary_config = get_provider_config(primary_provider)

    if primary_config["provider"] is not None and primary_config["api_key"] is not None:
        try:
            start_time = time.time()
            response = _call_provider_api(primary_config, prompt, max_tokens, temperature)
            end_time = time.time()

            if response is not None and len(response.strip()) > 0:
                provider_info["used_provider"] = primary_config["provider"]
                provider_info["used_model"] = primary_config["model_name"]
                provider_info["latency_ms"] = round((end_time - start_time) * 1000, 2)
                logger.info(f"Successfully called primary provider: {primary_provider}")
                return response, provider_info
            else:
                logger.warning(f"Primary provider {primary_provider} returned empty response")
        except Exception as e:
            logger.warning(f"Primary provider {primary_provider} failed: {e}")
            provider_info["error"] = str(e)

    # Try fallback provider if enabled
    if enable_fallback:
        logger.info(f"Primary provider failed or unavailable, attempting fallback provider: {fallback_provider}")
        fallback_config = get_provider_config(fallback_provider)

        if fallback_config["provider"] is not None and fallback_config["api_key"] is not None:
            try:
                start_time = time.time()
                response = _call_provider_api(fallback_config, prompt, max_tokens, temperature)
                end_time = time.time()

                if response is not None and len(response.strip()) > 0:
                    provider_info["used_provider"] = fallback_config["provider"]
                    provider_info["used_model"] = fallback_config["model_name"]
                    provider_info["fallback_used"] = True
                    provider_info["latency_ms"] = round((end_time - start_time) * 1000, 2)
                    logger.info(f"Successfully called fallback provider: {fallback_provider}")
                    return response, provider_info
                else:
                    logger.warning(f"Fallback provider {fallback_provider} returned empty response")
            except Exception as e:
                logger.warning(f"Fallback provider {fallback_provider} failed: {e}")
                provider_info["error"] = f"Fallback also failed: {e}"

    # If we got here, both providers failed
    logger.error("Both primary and fallback providers failed")
    return None, provider_info

def _call_provider_api(config: Dict[str, Any], prompt: str, max_tokens: int, temperature: float) -> Optional[str]:
    """
    Internal function to call a specific provider's API.

    Args:
        config: Provider configuration dictionary
        prompt: The prompt to send to the LLM
        max_tokens: Maximum tokens to generate
        temperature: Sampling temperature (0.0 to 1.0)

    Returns:
        Generated text or None if failed
    """
    try:
        if config["provider"] == "openrouter" or config["provider"] == "nvidia_nim" or config["provider"] == "openai":
            # Use OpenAI-compatible API
            from openai import OpenAI

            client = OpenAI(
                api_key=config["api_key"],
                base_url=config["api_base_url"]
            )

            response = client.chat.completions.create(
                model=config["model_name"],
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                temperature=temperature
            )

            return response.choices[0].message.content.strip()

        elif config["provider"] == "anthropic":
            # Use Anthropic API
            import anthropic

            client = anthropic.Anthropic(api_key=config["api_key"])

            response = client.messages.create(
                model=config["model_name"],
                max_tokens=max_tokens,
                temperature=temperature,
                messages=[{"role": "user", "content": prompt}]
            )

            return response.content[0].text.strip()

        else:
            logger.error(f"Unsupported LLM provider: {config['provider']}")
            return None

    except Exception as e:
        logger.error(f"Error calling LLM API for provider {config['provider']}: {e}")
        raise e

def call_llm_api(prompt: str, max_tokens: int = 500, temperature: float = 0.7) -> Optional[str]:
    """
    Call the configured LLM API with the given prompt (backward compatibility).
    This function maintains the original interface for existing code.

    Args:
        prompt: The prompt to send to the LLM
        max_tokens: Maximum tokens to generate
        temperature: Sampling temperature (0.0 to 1.0)

    Returns:
        Generated text or None if failed
    """
    response, _ = call_llm_api_with_fallback(prompt, max_tokens, temperature)
    return response