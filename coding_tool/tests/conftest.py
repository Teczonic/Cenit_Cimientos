import os
import sys

# El programa vive en coding_tool/ y reutiliza el catalogo de domain/ en la raiz del repo.
_AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _AQUI)
sys.path.insert(0, os.path.dirname(_AQUI))
