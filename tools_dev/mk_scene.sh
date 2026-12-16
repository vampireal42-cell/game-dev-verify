#!/usr/bin/env bash
# tools_dev/mk_scene.sh res://path/script.gd NodeName [Type] : writes the .tscn next to the script.
script="$1"; name="$2"; type="${3:-Node}"
file="${script#res://}"; file="${file%.gd}.tscn"
cat > "$file" <<EOT
[gd_scene format=3]

[ext_resource type="Script" path="$script" id="1"]

[node name="$name" type="$type"]
script = ExtResource("1")
EOT
echo "wrote $file"
