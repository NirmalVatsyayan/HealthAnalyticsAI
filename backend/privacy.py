"""
Hides mobile numbers before data leaves the server.

Everything the LLM-written queries return passes through hide_mobile_numbers(): the result
rows (which also go to the LLM provider) and the graph pictures. The check looks at the
values, not at the column names, so a query that renames or shortens the number is caught too.
"""

import re

# A "+" and 7 or more digits, or 8 or more digits in a row: a mobile number, perhaps cut short.
MOBILE_NUMBER = re.compile(r"\+\d{7,}|\d{8,}")


def hide(number):
    """+919876543210 becomes +91XXXXXXXX10"""
    return number[:3] + "X" * (len(number) - 5) + number[-2:]


def hide_mobile_numbers(value):
    """Hide every mobile number inside text, a list or a dictionary (also nested)."""
    if isinstance(value, str):
        return MOBILE_NUMBER.sub(lambda match: hide(match.group()), value)
    if isinstance(value, list):
        return [hide_mobile_numbers(item) for item in value]
    if isinstance(value, dict):
        return {key: hide_mobile_numbers(item) for key, item in value.items()}
    return value
