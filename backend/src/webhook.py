
import hmac
import hashlib
from fastapi import Request, HTTPException, status
from src.config import Config

async def verify_signature(request: Request):
    """
    Verifies the GitHub webhook signature.
    """
    signature = request.headers.get("X-Hub-Signature-256")
    if not signature:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing signature")
    
    secret = Config.WEBHOOK_SECRET
    if not secret:
        # Without a secret the sender cannot be verified, so refuse.
        raise HTTPException(status_code=500, detail="Webhook secret not configured")

    payload_body = await request.body()
    expected_signature = "sha256=" + hmac.new(secret.encode(), payload_body, hashlib.sha256).hexdigest()
    
    if not hmac.compare_digest(signature, expected_signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid signature")
    
    return True
