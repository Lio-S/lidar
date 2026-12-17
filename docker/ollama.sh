#!/usr/bin/env bash
# Ollama dans Docker, avec le GPU de WSL2 : modèle local de l'agent (DECISIONS.md, « Modèle local »).
# Idempotent : crée le conteneur s'il manque (ou si l'image a changé), le démarre s'il est arrêté,
# télécharge le modèle s'il manque (9,1 Go la première fois, en arrière-plan dans le conteneur).
# Lancé par .devcontainer/post-start.sh ; à la main : bash docker/ollama.sh (WSL2 ou Dev Container).
#
# GPU sans NVIDIA Container Toolkit : sous WSL2, CUDA passe par /dev/dxg et par les bibliothèques
# du pilote Windows (/usr/lib/wsl/lib), montées en lecture seule. Ces chemins sont ceux de WSL2,
# où tourne le démon Docker, même quand le script est lancé depuis le Dev Container.
set -euo pipefail

IMAGE=ollama/ollama:0.40.23
NOM=lidar-ollama
VOLUME=lidar-ollama        # modèles, conservés quand le conteneur est recréé
MODELE=ministral-3:14b     # = OLLAMA_MODELE (constants.py), vérifié par tests/test_ollama.py
CONTEXTE=16384             # = OLLAMA_CONTEXTE

if [ "$(docker inspect -f '{{.Config.Image}}' "$NOM" 2>/dev/null || true)" != "$IMAGE" ]; then
  docker rm -f "$NOM" >/dev/null 2>&1 || true
  # Port publié sur 127.0.0.1 seulement : visible de WSL2 et du Dev Container (--network=host),
  # pas du réseau.
  # OLLAMA_NO_CLOUD : aucun modèle distant, rien ne part vers ollama.com.
  # Flash attention et cache en 8 bits : 16 384 tokens de contexte tiennent entièrement sur le GPU.
  # Pas d'OLLAMA_DEBUG : au niveau trace, le journal écrit chaque token généré, coordonnées comprises.
  docker run -d --name "$NOM" --restart unless-stopped \
    --device /dev/dxg -v /usr/lib/wsl:/usr/lib/wsl:ro -e LD_LIBRARY_PATH=/usr/lib/wsl/lib \
    -e OLLAMA_NO_CLOUD=1 -e OLLAMA_FLASH_ATTENTION=1 -e OLLAMA_KV_CACHE_TYPE=q8_0 \
    -e OLLAMA_CONTEXT_LENGTH="$CONTEXTE" \
    -v "$VOLUME":/root/.ollama -p 127.0.0.1:11434:11434 "$IMAGE" >/dev/null
  echo "ollama : conteneur $NOM créé ($IMAGE)"
else
  docker start "$NOM" >/dev/null
fi

# Le serveur répond en quelques secondes
for _ in $(seq 30); do
  docker exec "$NOM" ollama list >/dev/null 2>&1 && break
  sleep 1
done

if docker exec "$NOM" ollama list | grep -q "^$MODELE "; then
  echo "ollama : $MODELE présent → http://127.0.0.1:11434"
else
  # -d : le téléchargement continue après la fin du script (post-start de VS Code)
  docker exec -d "$NOM" ollama pull "$MODELE"
  echo "ollama : téléchargement de $MODELE lancé (docker exec $NOM ollama list pour suivre)"
fi
