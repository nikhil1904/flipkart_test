from abc import ABC, abstractmethod


class Observers(ABC):

    @abstractmethod
    def update(self, *args, **kwargs):
        pass


class ConsoleObserver(Observers):
    #TODO
    def update(self, *args, **kwargs):
        print(args, kwargs)