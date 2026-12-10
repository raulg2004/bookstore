import os
import httpx
from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles

#the services are reached through the ports of Docker
HOST = os.environ.get("SERVICES_HOST", "http://host.docker.internal")
PORTS = {"order": 8001, "inventory": 8002, "payment": 8003, "delivery": 8004}

app = FastAPI()

@app.api_route("/api/{service}/{path:path}", methods=["GET", "POST", "PUT"])
async def forward(service: str, path: str, request: Request):
    """/api/order/orders  ->  the Order Service, path /orders"""
    if service not in PORTS:
        return Response(status_code=404)
    url = f"{HOST}:{PORTS[service]}/{path}"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            reply = await client.request(
                request.method, url, content=await request.body(), headers={"content-type": "application/json"}
            )
    except httpx.HTTPError:
        return Response(content='{"detail": "service not reachable"}', status_code=502, media_type="application/json")
    return Response(content=reply.content, status_code=reply.status_code, media_type="application/json")


app.mount("/", StaticFiles(directory="files", html=True))
