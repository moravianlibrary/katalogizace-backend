import io
from botocore.exceptions import ClientError
from fastapi import FastAPI, UploadFile
from fastapi.middleware.cors import CORSMiddleware
import urllib3
from dotenv import load_dotenv
from shared import MinIOClient
from shared.workflows import simple_workflow, EmptyModel

load_dotenv()

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

client = MinIOClient()
app = FastAPI()

origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def hello():
    return {"message": "Hello, World!!!"}


async def upload_image(image_file: UploadFile):
    content: bytes = await image_file.read()
    image_stream = io.BytesIO(content)

    try:
        client.upload_image("images", image_file.filename, image_stream, len(content))
        return {"filename": image_file.filename, "status": "uploaded"}
    except ClientError as e:
        return {"filename": image_file.filename, "status": "failed", "error": str(e)}


@app.post("/upload-images")
async def receive_images(image_files: list[UploadFile]):
    images = []
    for image_file in image_files:
        upload_result = await upload_image(image_file)
        images.append(upload_result)

    workflow_ref = simple_workflow.run_no_wait(EmptyModel())

    return {"images": images}
