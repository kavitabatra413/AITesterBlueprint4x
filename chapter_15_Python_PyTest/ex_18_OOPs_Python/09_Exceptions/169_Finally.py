try:
    a = int(input("Enter num 1"))
    b = int(input("Enter num 2"))
    c = a / b
    print(c)
except ValueError:
    print("Value Error")
except ZeroDivisionError:
    print("Div Error")
finally:
    print("I will always execute!")

#Enter num 10
#Enter num 20
#Div Error
#I will always execute!