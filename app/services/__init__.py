"""The rules of the app: what may happen, and what happens then. Nothing here knows about web requests.

A function gets an open database session, s, from whoever calls it. It raises an error from errors.py to refuse something, and
app/main.py turns that into an answer for the browser.
"""
