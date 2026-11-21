a = int(input("Enter num 1")) #20
b = int(input("Enter num 2")) #10
try:
    c = a/b
    print(c) #2.0
except ZeroDivisionError:
    print("Error bue to ZDE")


#ZeroDivisionError is a built-in exception (exception class) in Python.