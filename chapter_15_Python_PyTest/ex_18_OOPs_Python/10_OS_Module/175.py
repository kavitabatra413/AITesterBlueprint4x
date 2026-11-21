import os

print("CWD:", os.getcwd()) #CWD: current working directory
print("OS:", os.name) #OS: nt

folder = os.path.join(os.getcwd(), "demo_output")
print(folder) #absolute path to demo_output

os.makedirs(folder, exist_ok=True)

file_path = os.path.join(folder, "hello.txt")
with open(file_path, "w") as f:
    f.write("Hello from the os module")


print("Exists?", os.path.exists(file_path)) #Exists?
print("Size:", os.path.getsize(file_path), #"bytes") Size: 24 bytes
print("Files:", os.listdir(folder)) #Files: ['hello.txt']

os.remove(file_path)
os.rmdir(folder)
print("Cleaned up:", not os.path.exists(folder))#Cleaned up: True
