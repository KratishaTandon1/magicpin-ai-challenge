import urllib.request, json
try:
    req = urllib.request.Request(
        'https://generativelanguage.googleapis.com/v1beta/models?key=AIzaSyAadUd3cbujZpeYghH-muYpwHYfXkRmDwM', 
        headers={'Content-Type': 'application/json'}
    )
    print("Success:")
    print(urllib.request.urlopen(req).read().decode())
except urllib.error.HTTPError as e:
    print("HTTP Error:", e.code, e.read().decode())
except Exception as e:
    print("Error:", str(e))
