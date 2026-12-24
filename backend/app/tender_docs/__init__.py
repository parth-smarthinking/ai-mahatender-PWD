"""Create tender documents (DTP, notice, BOQ) from department-approved templates.

template.py   load a template version (fields, where each value goes)
values.py     check the officer's values and turn them into the text the documents print
pdf_fill.py   write values into the blank PDF pages
xls_fill.py   write values into the NIC BOQ workbook without disturbing it
generate.py   all three documents + the list of values inserted + consistency checks
"""
