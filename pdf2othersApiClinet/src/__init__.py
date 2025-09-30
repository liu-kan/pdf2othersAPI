"""
PDF2others API 客户端包
"""

__version__ = "1.0.0"
__author__ = "PDF2others Team"
__email__ = "team@pdf2others.com"

from main import main, PDF2othersClientApplication
from config import ClientConfig
from exceptions import PDF2othersClientError

__all__ = [
    "main",
    "PDF2othersClientApplication", 
    "ClientConfig",
    "PDF2othersClientError"
]