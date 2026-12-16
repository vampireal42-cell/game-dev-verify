class_name ExampleItem
extends Resource
## An example data resource for the data check.

@export var id: String = ""
@export var title: String = ""
@export var weight: float = 1.0
@export var kind: String = "tool"
@export_file("*.tscn") var scene: String = ""
