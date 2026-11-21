g = 10 # Global

class Person:
    i = 11 # Instance, Class , Attribute...property
    def print_infor(self):
        l = 10 # local l varaible
        print(l)
        print(self.l) #AttributeError: 'Person' object has no attribute 'l'

    def talk(self):
        print(self.i) # 11    
        print(g) #10

        b = Person()
        b.talk() # 11, 10
        b.print_infor() #10
