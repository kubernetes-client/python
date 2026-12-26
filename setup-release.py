# Copyright 2016 The Kubernetes Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from setuptools import setup

# Do not edit these constants. They will be updated automatically
# by scripts/update-client.sh.
CLIENT_VERSION = "37.0.0+snapshot"
PACKAGE_NAME = "kubernetes"
DEVELOPMENT_STATUS = "3 - Alpha"

# To install the library, run the following
#
# python setup.py install
#
# prerequisite: setuptools
# http://pypi.python.org/pypi/setuptools

EXTRAS = {
    'google-auth': ['google-auth>=1.0.1']
}
REQUIRES = []
with open('requirements.txt') as f:
    for line in f:
        line, _, _ = line.partition('#')
        line = line.strip()
        if not line or line.startswith('setuptools'):
            continue
        elif ';' in line:
            requirement, _, specifier = line.partition(';')
            for_specifier = EXTRAS.setdefault(':{}'.format(specifier), [])
            for_specifier.append(requirement)
        else:
            REQUIRES.append(line)

with open('test-requirements.txt') as f:
    TESTS_REQUIRES = f.readlines()

# The asyncio client (kubernetes.aio) ships in the same distribution, but its
# dependencies are only installed with the extra: pip install kubernetes[asyncio]
EXTRAS['asyncio'] = []
with open('requirements-asyncio.txt') as f:
    for line in f:
        line, _, _ = line.partition('#')
        line = line.strip()
        if line:
            EXTRAS['asyncio'].append(line)

with open('test-requirements-asyncio.txt') as f:
    TESTS_REQUIRES_ASYNCIO = f.readlines()


setup(
    name=PACKAGE_NAME,
    version=CLIENT_VERSION,
    description="Kubernetes python client",
    author_email="",
    author="Kubernetes",
    license_expression="Apache-2.0",
    url="https://github.com/kubernetes-client/python",
    keywords=["Swagger", "OpenAPI", "Kubernetes"],
    install_requires=REQUIRES,
    tests_require=TESTS_REQUIRES+TESTS_REQUIRES_ASYNCIO,
    extras_require=EXTRAS,
    packages=['kubernetes', 'kubernetes.base', 'kubernetes.client', 'kubernetes.config',
              'kubernetes.watch', 'kubernetes.client.api',
              'kubernetes.stream', 'kubernetes.client.models',
              'kubernetes.utils', 'kubernetes.client.apis',
              'kubernetes.dynamic', 'kubernetes.leaderelection',
              'kubernetes.leaderelection.resourcelock',
              'kubernetes.informer',
              'kubernetes.aio',
              'kubernetes.aio.client',
              'kubernetes.aio.client.api',
              'kubernetes.aio.client.models',
              'kubernetes.aio.config',
              'kubernetes.aio.dynamic',
              'kubernetes.aio.informer',
              'kubernetes.aio.leaderelection',
              'kubernetes.aio.leaderelection.resourcelock',
              'kubernetes.aio.stream',
              'kubernetes.aio.utils',
              'kubernetes.aio.watch',
              ],
    package_data={
        'kubernetes': ['py.typed'],
        'kubernetes.client': ['py.typed'],
    },
    include_package_data=True,
    long_description="Python client for kubernetes http://kubernetes.io/",
    python_requires='>=3.10',
    classifiers=[
        "Development Status :: %s" % DEVELOPMENT_STATUS,
        "Topic :: Utilities",
        "Intended Audience :: Developers",
        "Intended Audience :: Information Technology",
        "Operating System :: OS Independent",
        "Programming Language :: Python",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Programming Language :: Python :: 3.14",
    ],
)
