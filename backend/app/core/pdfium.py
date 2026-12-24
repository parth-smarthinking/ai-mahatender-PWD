"""One lock for every use of pdfium in this process.

pdfium (the C library under pypdfium2) is not thread-safe: two threads using it at the same
time crash the whole process with no Python error. Anything that opens a PDF with pypdfium2
(reading pages for the AI, filling tender templates) must hold this lock.
"""

import threading

PDFIUM_LOCK = threading.Lock()
