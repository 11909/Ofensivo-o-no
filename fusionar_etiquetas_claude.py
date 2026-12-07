# Celda para Colab: fusiona etiquetas_claude.csv en comentarios_redes.csv de Drive.
# Antes: sube etiquetas_claude.csv a la carpeta de Drive "ML /ofensivo_no_ofensivo".
# Solo llena filas que siguen sin clase; nunca toca filas manuales ni ya etiquetadas.
import os, shutil, pandas as pd
from datetime import datetime
CARPETA = next(p for p in ['/content/drive/MyDrive/ML /ofensivo_no_ofensivo',
                           '/content/drive/MyDrive/ML/ofensivo_no_ofensivo'] if os.path.isdir(p))
csv = f'{CARPETA}/comentarios_redes.csv'
shutil.copy(csv, f'{CARPETA}/comentarios_redes_respaldo_{datetime.now():%Y%m%d-%H%M}.csv')
df = pd.read_csv(csv, dtype=str, keep_default_na=False)
et = pd.read_csv(f'{CARPETA}/etiquetas_claude.csv', dtype=str, keep_default_na=False).set_index('id')
libre = (df['clase'].str.strip() == '') & (df['origen_clase'] != 'manual') & df['id'].isin(et.index)
for col in ['clase', 'etiqueta', 'origen_clase']:
    df.loc[libre, col] = df.loc[libre, 'id'].map(et[col])
df.to_csv(csv, index=False, encoding='utf-8')
print(f'Fusionadas {libre.sum()} de {len(et)} etiquetas. Pendientes que quedan: {(df.clase.str.strip()=="").sum()}')
# Para quitarlas después: filas con origen_clase == 'modelo:claude' -> vaciar clase, etiqueta y origen_clase.
