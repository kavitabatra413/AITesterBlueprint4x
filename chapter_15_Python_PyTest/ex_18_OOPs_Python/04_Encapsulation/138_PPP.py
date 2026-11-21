class TestExample:
    def __init__(self):
        self.driver = "Chrome"
        self._config = "STAG"
        self.__api__key = "ABC12345"

    def show(self):
        print(f"Driver: {self.driver}") #Driver: Chrome
        print(f"Config: {self._config}") #Config: STAG
        print(f"API Key: {self.__api__key}") #API Key: ABC12345


    def __private_method1(self):
        pass

    def __private_method2(self):
        pass
#Pass Means do nothing.
#It is used as a placeholder when you don't want to write the method implementation yet.

    def work(self):
        self.__private_method1()
        self.__private_method2()


obj = TestExample()
obj.show()
obj.work()


# Access levels:
# print(obj.driver)          # ✅ Public — accessible
# print(obj._config)         # ⚠️ Protected — accessible but discouraged
# print(obj.__api__key)     # ❌ Private — AttributeError

#f stands for formatted string.
#It allows you to insert variable values directly inside a string using {}.
