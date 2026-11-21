class Bank:

    def __init__(self, account_number, balance):
        self.balance = balance  # public
        self.__account_number = account_number  # Private

    def check_balance(self):
        print(self.balance)

    def deposit(self, amount):
        self.balance = self.balance + amount

    def show_me_account_number(self, is_auth):
        if is_auth == True:
            print(self.__account_number) #9876543210
        else:
            print("Not Allowed!")


icici = Bank(9876543210, 100)
icici.deposit(100)
icici.check_balance() #200
print(icici.__account_number)
#AttributeError: 'Bank' object has no attribute '__account_number'. Did you mean: '_Bank__account_number'?
# if you are cashier you can see the a/c becoz of the ecapsulation.
icici.show_me_account_number(True)