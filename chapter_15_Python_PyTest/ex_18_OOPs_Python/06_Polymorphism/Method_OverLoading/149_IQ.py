class Browser:

    def make_http_request(self, url):
        print("Hi, Lets make the HTTP request without auth", url)

    def make_http_request(self, url, auth=None):
        print("Hi, Lets make the HTTP request with auth", url, auth)


t = Browser()
t.make_http_request("google.com","admin") #Hi, Lets make the HTTP request with auth google.com admin

# 2 methods with same name but different parameters are not allowed in python.
# The last method will override the previous one.