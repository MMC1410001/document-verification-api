from fastapi import FastAPI
from whatsapp import router as whatsapp_router
from flowing import router as flow_router
from run import router as verify_router
from dotenv import load_dotenv
import uvicorn
import os

# Load environment variables
load_dotenv()

app = FastAPI()

# Include routers
app.include_router(whatsapp_router)
app.include_router(flow_router) 
app.include_router(verify_router)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8010))
    uvicorn.run("main:app", host="0.0.0.0", port=port)

#uvicorn main:app --host 0.0.0.0 --port 8005 --reload



