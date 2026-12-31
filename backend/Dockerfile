# 1. Partimos de una imagen oficial de Linux con Python 3.11 muy ligera
FROM python:3.11-slim

# 2. Creamos la carpeta /app dentro del contenedor y nos movemos a ella
WORKDIR /app

# 3. Copiamos primero solo el requirements.txt e instalamos las librerías
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Copiamos el resto del código (app.py) dentro de /app
COPY . .

# 5. Documentamos que este contenedor usará el puerto 5000 internamente
EXPOSE 5000

# 6. El comando que se ejecutará cuando el contenedor arranque
CMD ["python", "app.py"]