class Car:
    name: None
    make: None
    model: None

    def __init__(self, o_name, o_make, o_model):
        self.name = o_name
        self.make = o_make
        self.model = o_model

    def start_engine(self):
        print("Starting a car with the name " + self.name)
        print("Starting a car with the make " + self.make)
        print("Starting a car with the model " + self.model)



lambo = Car("Lambo", "V6", "2023")
lambo.start_engine()
#Starting a car with the name Lambo
#Starting a car with the make V6
#Starting a car with the model 2023

mg_hector = Car("Hector","1.5+ Turbo","2024")
mg_hector.start_engine()
#Starting a car with the name Hector
#Starting a car with the make 1.5+ Turbo
#Starting a car with the model 2024