import hashlib
import math
import re
import subprocess

# English words without a meaning of their own (list of the nltk library), left out when titles are compared
STOPWORDS = frozenset("""
i me my myself we our ours ourselves you your yours yourself yourselves he him his himself she her hers herself it its
itself they them their theirs themselves what which who whom this that these those am is are was were be been being have
has had having do does did doing a an the and but if or because as until while of at by for with about against between
into through during before after above below to from up down in out on off over under again further then once here there
when where why how all any both each few more most other some such no nor not only own same so than too very s t can will
just don should now d ll m o re ve y ain aren couldn didn doesn hadn hasn haven isn ma mightn mustn needn shan shouldn
wasn weren won wouldn
""".split())


def get_video_info(path):
    """Asks ffmpeg for the length of a video: hours, minutes, seconds."""
    process = subprocess.run(['/usr/bin/ffmpeg', '-hide_banner', '-i', path], stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
    duration = re.search(r"Duration:\s(\d+):(\d+):(\d+)", process.stdout.decode("UTF-8", "replace"))
    if not duration:
        raise ValueError('ffmpeg finds no length in ' + path)
    hours, minutes, seconds = (int(part) for part in duration.groups())
    return {'hours': hours, 'minutes': minutes, 'seconds': seconds}


def make_cache_key(prefix, *parts):
    """
    Create a Memcached-safe cache key by hashing if necessary.
    
    Memcached has restrictions on cache keys:
    - No spaces or control characters
    - Maximum 250 bytes length
    
    This function constructs a key from prefix and parts, and hashes it
    if it contains spaces, special characters, or exceeds 200 bytes (safe limit).
    
    Args:
        prefix: The key prefix (e.g., 'category_image')
        *parts: Variable parts to include in the key (e.g., category name)
    
    Returns:
        A normalized cache key string safe for Memcached
    """
    # Construct the key string
    key_parts = [str(part) for part in parts]
    key_string = ':'.join([prefix] + key_parts)
    
    # Check if key needs hashing:
    # 1. Contains spaces or control characters
    # 2. Exceeds 200 bytes (safe limit, Memcached allows 250)
    needs_hashing = (
        ' ' in key_string or
        '\x00' in key_string or
        len(key_string.encode('utf-8')) > 200
    )
    
    if needs_hashing:
        # Hash the entire key and use hex digest (64 chars, always safe)
        key_hash = hashlib.sha256(key_string.encode('utf-8')).hexdigest()
        return f'{prefix}:{key_hash}'
    
    return key_string


def prettify(string):
    string = string.lower()
    string = string.replace('-', ' ')
    string = string.strip()
    string = string.replace(' ', '-')
    string = re.sub(r'[^A-Za-z0-9\-]+', '', string)
    string = re.sub('-+', '-', string)
    return string


def pre_process(text):
    text = text.lower()                          # lowercase
    text = re.sub("<!--?.*?-->", "", text)       # remove tags
    text = re.sub(r"(\d|\W)+", " ", text)        # remove special characters and digits
    return text


def clean_user_data(text):
    """The words of a title that count when titles are compared."""
    # "cannot" and a few others are two words, as in the nltk library that was used before
    text = re.sub(r"\b(can(?=not\b)|gim(?=me\b)|gon(?=na\b)|got(?=ta\b)|lem(?=me\b)|wan(?=na\b))", r"\1 ", pre_process(text))
    return [word for word in text.split() if word not in STOPWORDS]


def get_similar_questions(user_ques, question):
    """How similar are two titles, from 0 to 1? (cosine of the words they contain). user_ques is a result of clean_user_data()."""
    question = clean_user_data(question)
    total = user_ques + question
    in_user = sum(word in user_ques for word in total)
    in_question = sum(word in question for word in total)
    in_both = sum(word in user_ques and word in question for word in total)
    return in_both / math.sqrt(in_user * in_question) if in_both else 0.0
