from fastapi import FastAPI

app = FastAPI(
    title="Spotly API",
    description="Event ticket reservation system",
    version="0.1.0",
)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "spotly-api",
        "version": "0.1.0",
    }
