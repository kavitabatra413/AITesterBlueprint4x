try:
    data = open("09_Exceptions/test.json").read()
    print(data)
except FileNotFoundError as fnf:
    print(fnf)

    #[Errno 2] No such file or directory: '09_Exceptions/test.json'
    #open() uses the Current Working Directory (CWD) to resolve relative file paths