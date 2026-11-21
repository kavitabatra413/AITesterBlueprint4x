from abc import ABC,abstractmethod

class Father(ABC):
    def __init__(self, name):
        self.name = name

    @abstractmethod
    def loan(self):
        pass

class Amit(Father):

    def loan(self):
        print("Giving the 50K loan")

amit = Amit("AMIT SHARMA")
amit.loan() #Giving the 50K loan

#ABC stands for Abstract Base Class.
#It is a parent class that other classes inherit from.
#It acts as a blueprint.
#We generally don't create objects directly from an abstract class.
#@abstractmethod is a decorator.
#- It tells Python that a method must be implemented by the child class.
#- If a child class does not implement the abstract method, Python will not allow you to create its object.