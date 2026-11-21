from abc import ABC, abstractmethod

class GearBox(ABC):
    @abstractmethod
    def setGear(self):
        pass

class Engine:
    @abstractmethod
    def start(self):
        pass

    @abstractmethod
    def stop(self):
        pass

# car implements all abstract methods of Engine and GearBox. So, it is a concrete class.
class Car(Engine,GearBox):
    def start(self):
        print("Starting")

    def stop(self):
        print("Stop")

    def setGear(self):
        print("Gearbox is ready")

    def drive(self):
        self.start()
        self.setGear()
        self.stop()


tesla = Car()
tesla.drive()


#drive() is a normal instance method
#Its purpose is to combine multiple operations into one complete action: driving the car.
#Starting
#Gearbox is ready
#Stop
