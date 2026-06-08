"""
Compiler helper modules — static Python functions that get embedded
into compiled pipeline scripts at compile time.

These are normal .py files that can be opened, edited, debugged, and tested
independently. The compiler reads them via ast.parse() and injects them
into the generated module.
"""
