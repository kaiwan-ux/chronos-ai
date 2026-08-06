from typing import Dict, List
from pydantic import AliasChoices, BaseModel, Field


class ExtractedEntity(BaseModel):
    """
    Representation of an entity node extracted from text.
    """
    name: str = Field(..., validation_alias=AliasChoices("name", "id"), description="The entity name")
    type: str = Field(..., description="The type of the entity, e.g. 'TECHNOLOGY', 'CONCEPT', 'PERSON', 'ORGANIZATION', 'PROCESS'")
    properties: Dict[str, str] = Field(default_factory=dict, description="Key-value pairs of additional attributes or properties")
    source_text: str = Field(default="", description="The snippet of text from which this entity was extracted")


class ExtractedRelationship(BaseModel):
    """
    Representation of a directed relationship edge between two entities.
    """
    source: str = Field(..., validation_alias=AliasChoices("source", "subject"), description="Name of the source entity")
    target: str = Field(..., validation_alias=AliasChoices("target", "object"), description="Name of the target entity")
    relation_type: str = Field(..., validation_alias=AliasChoices("relation_type", "predicate"), description="The relationship type")
    properties: Dict[str, str] = Field(default_factory=dict, description="Key-value pairs of relationship properties")


class ExtractionResult(BaseModel):
    """
    Structured extraction payload containing a list of entities and relationships.
    """
    entities: List[ExtractedEntity] = Field(default_factory=list, description="List of extracted entities")
    relationships: List[ExtractedRelationship] = Field(default_factory=list, description="List of extracted relationships between those entities")

