"""Optional explicit network step. Download the semantic model before starting the app."""
from sentence_transformers import SentenceTransformer
if __name__=="__main__":
    model=SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2",device="cpu")
    print("Cached MiniLM embedding model; dimensions:", model.get_sentence_embedding_dimension())
