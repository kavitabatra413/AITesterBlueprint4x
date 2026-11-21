import requests

try:
    url = input("Enter the url")
    response = requests.get(url=url)
    print(response.status_code)
except requests.exceptions.ConnectionError:
    print("Exception due to connection error")
except requests.exceptions.Timeout:
    print("Exception due to connection error")
except Exception as e:
    print(e)

#requests is a Python library used to send HTTP requests and communicate with web servers, APIs, and websites.
#You can use the requests library to:
#- Send GET requests to fetch data.
#- Send POST requests to create data.
#- Send PUT requests to update data.
#- Send DELETE requests to delete data.
#- Validate API responses and status codes.

#Enter the urlhttps://www.python.org
#200
#Exception is a built-in Python class
#e stores the exception object in a variable called e
