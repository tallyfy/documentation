"""Put a plain word in place of a marketing word, in text that a script generates.

generate-snippets.py and generate-related-articles.py use it, each with its own table of words.
"""
import re


def put_plain_words(text: str, table: dict) -> str:
	"""Swap each word of `table` for its plain one, and keep the sentence around it right.

	A word that starts with a capital keeps it, and an "a" or "an" in front follows the new word.
	"""
	# A capital "A" inside a sentence is a name, as in "Step A", so it is no article.
	article_in_front = r'(?-i:(an?|(?<!\w )An?)(\s+))'
	for word, plain in table.items():
		def swap(found):
			article, space, old = found.groups()
			new = plain[0].upper() + plain[1:] if old[0].isupper() else plain
			if not article:
				return new
			# No "u" here: "use" sounds like "you", so it takes "a".
			return article[0] + ('n' if plain[0] in 'aeio' else '') + space + new

		text = re.sub(rf'\b{article_in_front}?({re.escape(word)})\b', swap, text, flags=re.IGNORECASE)
	return text
