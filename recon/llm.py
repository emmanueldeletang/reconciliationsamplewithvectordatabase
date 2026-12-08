"""Optional Azure OpenAI chat helper (Entra ID by default). Returns None when not configured."""

from __future__ import annotations


def make_chat(settings):  # pragma: no cover - needs Azure OpenAI
    if not settings.llm_enabled:
        return None
    from openai import AzureOpenAI

    if settings.azure_openai_api_key:
        client = AzureOpenAI(azure_endpoint=settings.azure_openai_endpoint, api_key=settings.azure_openai_api_key,
                             api_version="2024-10-21")
    else:
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider

        provider = get_bearer_token_provider(DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default")
        client = AzureOpenAI(azure_endpoint=settings.azure_openai_endpoint, azure_ad_token_provider=provider,
                             api_version="2024-10-21")

    def chat(prompt: str) -> str:
        resp = client.chat.completions.create(model=settings.azure_openai_chat_deployment, temperature=0,
                                              messages=[{"role": "user", "content": prompt}], max_tokens=300)
        return resp.choices[0].message.content or ""

    return chat
