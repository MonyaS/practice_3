import uuid
from typing import List

from itstep_file_server_client import FileServerService
from itstep_logger import get_logger
from langchain_classic.text_splitter import RecursiveCharacterTextSplitter
from langchain_core.documents import Document

from apps.documents.milvus_services import TextExtractor

log = get_logger()
file_helper: FileServerService = FileServerService(
    files_directory="runtime/files", user_id="1242", sub_data="sin212"
)


# Load documents from URLs
def process_documents(urls: List[str]) -> List[Document]:
    documents = []

    # Split text into chunks
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,  # size of each chunk in characters
        chunk_overlap=150,  # overlap between chunks
        separators=[
            "\n\n",
            "\n",
            ". ",
            "! ",
            "? ",
            " ",
            ""
        ]
    )
    for url in urls:
        try:
            # Download file from cloud
            if file_helper.is_link(url):
                file = file_helper.download_file(url)
            else:
                file = url
            if not file:
                log.warning(f"Warning: Failed to download document {url}")
                continue

            text = TextExtractor(file).get_text()
            if not text:
                log.warning(f"Warning: Failed to get text document {url}")
                continue

            document_id = str(uuid.uuid4())
            base_doc = Document(
                page_content=text,
                metadata={
                    "source": url,
                    "doc_id": document_id,
                    "source_type": "text"
                }
            )

            chunks = text_splitter.split_documents([base_doc])
            for i, doc in enumerate(chunks):
                doc.metadata["chunk_index"] = i
            documents.extend(chunks)
        except Exception as e:
            print(f"Warning: Failed to load document from {url}: {str(e)}")

    return documents
