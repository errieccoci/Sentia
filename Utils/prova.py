
from google import genai
PROMPT = """
Questo è un prompt di prova per capire le tue capacità interfacciandoci 
tramite la libreria google usando il modulo genai di python. 
Voglio capire i dati che puoi tirare fuori. In particolare
ho delle domande: 
1) Sei in grado di accorpare nello stesso oggetto GeneralContentResponse sia una parte testuale
sia una parte json (o altri tipi di dati) che siano facilmente estraibili?
2) Come si comporta la memorizzazione della chat tramite questa libreria?
riesci a memorizzare i messaggi che ti ho mandato tramite questa interfaccia?
se chiudo il computer, tu riesci comunque a tenere memorizzati quei dati?
"""
GEMINI_API_KEY = "AIzaSyCgMl8IIkiawlfdcIH50eFQvzE32WYmGzg"
GEMINI_MODEL = "gemini-2.5-flash"
def gemini_send(prompt):
    """
    Send a prompt to gemini and return the entyre response
    """
    client_gemini = genai.Client(
    api_key=GEMINI_API_KEY, 
    http_options={'api_version': 'v1beta'} 
    )
    try:
        return client_gemini.models.generate_content(
            model=GEMINI_MODEL, 
            contents=prompt
        )
    except Exception as e:
        print(f"Gemini send parting error: {e}")
        return None 
    
result = gemini_send(PROMPT)

print(result)