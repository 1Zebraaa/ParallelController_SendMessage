from setuptools import find_packages
from setuptools import setup

setup(
    name='parallelController_RT',
    version='0.0.0',
    packages=find_packages(
        include=('parallelController_RT', 'parallelController_RT.*')),
)
