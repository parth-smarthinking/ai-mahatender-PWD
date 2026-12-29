"""Create tender documents (DTP, notice, BOQ).

For a draft with a setup (division, office, kinds of work), built from clauses:

division.py    a division's own files: offices, money rules, DTP formats, kinds of work
template.py    `compose`: the form and documents for one setup
rules.py       the values code works out: estimated cost, deposits, fee, periods
assemble.py    which clauses are printed; what a version keeps of them
markup.py      the small markup of a clause and its {blanks}
docx_build.py  the Word document, with Schedule B, the bidder's papers and the index
pdf_export.py  Word -> PDF, and on which page each section starts
checks.py      proof, from the finished files, that they are right

For a draft begun with one of the older formats, stamped on one past tender's PDF:

template.py   load a template version (fields, where each value goes)
values.py     check the officer's values and turn them into the text the documents print
pdf_fill.py   write values into the blank PDF pages
xls_fill.py   write values into the NIC BOQ workbook without disturbing it
schedule.py   Schedule B pages for those PDFs
generate.py   both ways: all three documents + the list of values inserted + consistency checks
"""
