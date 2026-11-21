
class Car:
    def __init__(self):
        self.public_pramod = "pramod"
        self._protected_baby = "demo123"
        self.__private_baby = "demo123"

    def nany(self):
        self.__password_yogesh_private = "345"

    def wife(self):
        print(self.__private_baby)

    def mother(self):
            print(self.__private_baby)

object_ref = Car()
print(object_ref.public_pramod) #pramod
print(object_ref.__private_baby) #AttributeError: 'Car' object has no attribute '__private_baby'
print(object_ref._Car__private_baby) #123
object_ref.wife() #demo123
object_ref.mother() #demo123

#Public,	self.name,	Accessible everywhere
#Protected,	self._name,	Accessible, but intended for internal/subclass use
#Private,	self.__name,	Name-mangled by Python