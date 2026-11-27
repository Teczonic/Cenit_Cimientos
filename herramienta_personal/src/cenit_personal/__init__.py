"""CENIT: herramienta personal conectada al segundo cerebro de Moshe.

Arquitectura hexagonal (*Ports and Adapters*): cada módulo (`consola`, `estudio`, `analisis`,
`agenda`, `tablero`) define sus puertos y servicios; `nucleo` da la base de datos, la caché, la
bóveda Markdown y el motor de sincronización; `contenedor.py` es el único que conoce las clases
concretas (*Composition Root*).
"""

__version__ = "3.0.0"
NOMBRE = "CENIT"
