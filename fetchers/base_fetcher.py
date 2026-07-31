from abc import ABC, abstractmethod


class BaseFetcher(ABC):

    @abstractmethod
    def fetch(self):
        """ニュースを取得する"""
        pass