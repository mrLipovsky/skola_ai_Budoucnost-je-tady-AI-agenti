import os
from typing import List
from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from langchain_ollama import ChatOllama
from dotenv import load_dotenv

load_dotenv()


# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

# model
# llm2 = ChatOllama(
#     model="gpt-oss",
#     temperature=0,
# )


class Movie(BaseModel):
    """A movie with details."""

    title: str = Field(..., description="The title of the movie")
    year: int = Field(..., description="The year the movie was released")
    director: str = Field(..., description="The director of the movie")
    rating: float = Field(..., description="The movie's rating out of 10")


class Movies(BaseModel):
    recommendation: List[Movie]


llm_with_structure = llm.with_structured_output(Movies)
response = llm_with_structure.invoke(
    "Dej mi doporuceni pro 5 komedii, na zlepseni nalady."
)
print(response.model_dump_json())

# llm2_with_structure = llm2.with_structured_output(Movie)
# response = llm2_with_structure.invoke(
#     "Dej mi doporuceni pro 5 komedii, na zlepseni nalady."
# )
# print(response.model_dump_json())
