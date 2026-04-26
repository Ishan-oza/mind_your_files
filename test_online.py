import logging
from service.ocr import extract
from models.online import categorize_text, set_api_key

logging.basicConfig(level=logging.DEBUG)

set_api_key('AIzaSyAizZC8WM0uOIqvpgYix8RtDOHhre6ce-U')
categories = ['Engineering Notes', 'Software Documentation', 'Automotive', 'Random', 'Other']
d_pdf = extract('M1_Notes.pdf')

try:
    cat = categorize_text(d_pdf['text'], categories)
    print("FINAL CAT:", cat)
except Exception as e:
    print("ERROR:", e)
