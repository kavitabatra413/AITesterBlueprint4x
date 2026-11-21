class Home:
      def __init__(self):
        self.public_var = "father"
        self._protected_var = "brother"
        self.__private_var= "baby"

        def mom(self):
            print(self.__private_var)
            self.__wife()

        def __wife(self): #private method
            print("Private Wife")


object_ref = Home()
object_ref.__wife() #AttributeError: 'Home' object has no attribute '__wife'
object_ref.__private_var #AttributeError: 'Home' object has no attribute '__private_var'. Did you mean: '_Home__private_var'?