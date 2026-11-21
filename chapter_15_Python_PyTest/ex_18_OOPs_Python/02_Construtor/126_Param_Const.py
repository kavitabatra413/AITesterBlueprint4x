class Dog:
     # Attributes - Instance variables | Data variables
    name = None
    breed = None
    height = None
    weight = None
    race = None


    def __init__(self,nameGiven, breedGiven):
        print("Param C")
        self.name = nameGiven
        self.breed = breedGiven

    def bark(self):
        print("Barking! -> ",self.name)


    def talk(self):
        print("talking")

chow = Dog("chow","mastiff")
chow.bark()
#Param C
#Barking! ->  chow

desi = Dog("rancho","desi")
desi.bark()
#Param C
#Barking! ->  rancho

# This will not call the Default PARAM, we don't have defalt c
#TypeError: Dog.__init__() missing 2 required positional arguments: 'nameGiven' and 'breedGiven'
straydog = Dog()