from dotenv import load_dotenv
import os
class VWOLoginPage:

    def __init__(self, email_arg, password_arg):

        self.email = email_arg
        self.password = password_arg

    def login_confirm(self):
        load_dotenv()
        if self.email == os.getenv("USERNAME") and self.password == os.getenv("PASSWORD"):
            print("Allowed, Login Sucess")
        else:
            print("Login Failed")


email = input("Enter the vwo login email ")
password = input("Enter the vwo login password ")

vwo_object_ref = VWOLoginPage(email,password)
vwo_object_ref.login_confirm()
print(vwo_object_ref.password)

print(os.name)

#It is picking the expected email and password from your .env file, using load_dotenv().
#NOT directly from the input you enter.
#.env file shud be as below:
#USERNAME=test@gmail.com
#PASSWORD=Test123
#Enter the vwo login email abc
#Enter the vwo login password abc
#Login Failed
#abc
#nt
