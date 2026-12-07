import pandas as pd
import pdfplumber
from spire.doc import Document
from spire.presentation import Presentation, IAutoShape


class TextExtractor:

    def __init__(self, file):
        self.file = file
        self.file_ext = file.split(".")[-1]

    def get_text(self):
        match self.file_ext:
            case "txt":
                with open(self.file, "r", encoding="utf-8") as f:
                    text = f.read()
                return text
            case "doc" | "docx" | "docm" | "dot" | "dotx" | "dotm" | "odt":
                return self.get_text_from_doc_docx()
            case "xls" | "xlsx":
                return self.get_text_from_tables()
            case "csv":
                return self.get_text_from_csv()
            case "pdf":
                return self.get_text_from_pdf()
            case "ppt" | "pptx":
                return self.get_text_from_ppt_pptx()
            case _:
                return None

    def get_text_from_doc_docx(self):
        # Load the Word .docx or .doc file
        document = Document()
        document.LoadFromFile(self.file)

        # Get all text
        text = document.GetText()
        text = text.replace("Evaluation Warning: The document was created with Spire.Doc for Python.", "")
        document.Close()
        return text

    def get_text_from_pdf(self):
        text = ""
        with pdfplumber.open(self.file) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                text += t + '\n'
        return text

    def get_text_from_tables(self):
        df = pd.read_excel(self.file)
        return df.to_string(header=False, index=False)

    def get_text_from_csv(self):
        df = pd.read_csv(self.file)
        return df.to_string(header=False, index=False)

    def get_text_from_ppt_pptx(self):
        # Load the Word .docx or .doc file
        presentation = Presentation()
        presentation.LoadFromFile(self.file)

        # Create a list
        text = []

        # Loop through the slides in the document
        for slide_index, slide in enumerate(presentation.Slides):
            # Loop through the shapes in the slide
            for shape in slide.Shapes:
                # Check if the shape is an IAutoShape object
                if isinstance(shape, IAutoShape):
                    # Loop through the paragraphs in the shape
                    for paragraph in shape.TextFrame.Paragraphs:
                        # Get the paragraph text and append it to the list
                        text.append(paragraph.Text + '\n')
        # Get all text
        text = "".join(text)
        text = text.replace("Evaluation Warning: The document was created with Spire.Doc for Python.", "")
        return text
