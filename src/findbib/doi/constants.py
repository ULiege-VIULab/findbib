"""Constant tables of doi2bib (values unchanged from the standalone script)."""
from __future__ import annotations

from typing import Dict, List, Tuple

# --- CVPR / CVPRW city-per-year lookup --------------------------------------
CVPR_CITY_BY_YEAR: Dict[int, str] = {
    1999: 'city-fortcollins',
    2000: 'city-hilton',
    2001: 'city-kauai',
    2003: 'city-madison',
    2004: 'city-washington',
    2005: 'city-sandiego',
    2006: 'city-newyork',
    2007: 'city-minneapolis',
    2008: 'city-anchorage',
    2009: 'city-miami',
    2010: 'city-sanfrancisco',
    2011: 'city-coloradosprings',
    2012: 'city-providence',
    2013: 'city-portland',
    2014: 'Columbus, Ohio, USA',
    2015: 'city-boston',
    2016: 'city-lasvegas',
    2017: 'city-honolulu',
    2018: 'city-saltlake',
    2019: 'city-longbeach',
    2020: 'city-seattle',
    2021: 'city-nashville',
    2022: 'city-neworleans',
    2023: 'city-vancouver',
    2024: 'city-seattle',
    2025: 'city-nashville',
}


# --- Title-protection words -------------------------------------------------
# Words that must be kept inside braces in the title to protect their case.
ACRONYMS:     List[str] = ['IoT']
# Cities (the conferences of the findbib library, strings.bib), not those that are
# common words (Anchorage, Phoenix, Providence).
CITIES: List[str] = [
    'Aberdeen', 'Abu Dhabi', 'Addis Ababa', 'Amsterdam', 'Athens', 'Atlanta',
    'Auckland', 'Austin', 'Baltimore', 'Bangalore', 'Barcelona', 'Beijing',
    'Berkeley', 'Berlin', 'Bordeaux', 'Boston', 'Brisbane', 'Brussels',
    'Budapest', 'Cambridge', 'Cancun', 'Cardiff', 'Chicago', 'Colorado Springs',
    'Columbus', 'Copenhagen', 'Corvallis', 'Dallas', 'Davos', 'Denver',
    'Dubai', 'Dublin', 'Edinburgh', 'Eindhoven', 'Englewood Cliffs', 'Florence',
    'Fort Collins', 'Fukuoka', 'Geneva', 'Glasgow', 'Goslar', 'Greenville',
    'Hanoi', 'Hilton Head', 'Hong Kong', 'Honolulu', 'Kauai', 'Kigali',
    'Kolkata', 'Kuala Lumpur', 'Kyoto', 'Lake Placid', 'Lake Tahoe', 'Las Vegas',
    'Lausanne', 'Lecco', 'Liege', 'Liège', 'Montréal', 'Québec', 'Zürich', 'Malmö', 'Cancún', 'Kraków', 'Saint-Étienne', 'Lille', 'Limassol', 'Lisbon',
    'London', 'Long Beach', 'Los Angeles', 'Lyon', 'Maastricht', 'Macau',
    'Madison', 'Malm\\', 'Manchester', 'Melbourne', 'Miami', 'Milan',
    'Minneapolis', 'Montreal', 'Mount Pleasant', 'Mountain View', 'Munich', 'Nashville',
    'New Haven', 'New Orleans', 'New York', 'New York City', 'Newcastle', 'Niagara Falls', 'Orlando',
    'Osaka', 'Ottawa', 'Oxford', 'Palo Alto', 'Paris', 'Perth',
    'Philadelphia', 'Pittsburgh', 'Portland', 'Porto', 'Prague', 'Princeton',
    'Qingdao', 'Quebec', 'Quebec City', 'Reykjavik', 'Rio de Janeiro', 'Salt Lake City',
    'San Diego', 'San Francisco', 'San Jose', 'San Juan', 'Santa Barbara', 'Santa Clara',
    'Santa Rosa', 'Santiago', 'Seattle', 'Seoul', 'Sheffield', 'Shenzhen',
    'Singapore', 'Snowmass', 'Stanford', 'Stockholm', 'Swansea', 'Sydney',
    'Taipei', 'Tel Aviv', 'Thessaloniki', 'Tokyo', 'Toronto', 'Toulon',
    'Tucson', 'Vancouver', 'Venice', 'Verona', 'Vienna', 'Waikoloa',
    'Washington', 'West Lafayette', 'York', 'Zurich',
]
COUNTRIES: List[str] = [
    'Afghan', 'Afghanistan', 'Africa', 'African', 'Albania', 'Algeria', 'Algerian',
    'Alpine', 'Alps', 'America', 'American', 'Americas', 'Amharic', 'Andorra',
    'Angola', 'Antarctic', 'Antarctica', 'Antigua and Barbuda', 'Arab', 'Arabic', 'Arctic',
    'Argentina', 'Argentine', 'Argentinian', 'Armenia', 'Armenian', 'Asia', 'Asian',
    'Atlantic', 'Australia', 'Australian', 'Austria', 'Austrian', 'Azerbaijan', 'Azerbaijani',
    'Bahamas', 'Bahrain', 'Balkan', 'Baltic', 'Bangla', 'Bangladesh', 'Bangladeshi',
    'Barbados', 'Basque', 'Belarus', 'Belarusian', 'Belgian', 'Belgium', 'Belize',
    'Bengali', 'Benin', 'Bhutan', 'Bolivia', 'Bolivian', 'Bosnia and Herzegovina', 'Bosnian',
    'Botswana', 'Brazil', 'Brazilian', 'Britain', 'British', 'Brunei', 'Bulgaria',
    'Bulgarian', 'Burkina Faso', 'Burmese', 'Burundi', 'Cabo Verde', 'Californian', 'Cambodia',
    'Cambodian', 'Cameroon', 'Canada', 'Canadian', 'Cantonese', 'Caribbean', 'Catalan',
    'Central African Republic', 'Chad', 'Chile', 'Chilean', 'China', 'Chinese', 'Colombia',
    'Colombian', 'Comoros', 'Congo', 'Costa Rica', 'Croatia', 'Croatian', 'Cuba',
    'Cuban', 'Cypriot', 'Cyprus', 'Cyrillic', 'Czech', 'Czech Republic', 'Czechia',
    'Danish', 'Denmark', 'Devanagari', 'Djibouti', 'Dominica', 'Dominican Republic', 'Dutch',
    'Ecuador', 'Egypt', 'Egyptian', 'El Salvador', 'Emirati', 'England', 'English',
    'Equatorial Guinea', 'Eritrea', 'Estonia', 'Estonian', 'Eswatini', 'Ethiopia', 'Ethiopian',
    'Eurasian', 'Europe', 'European', 'Farsi', 'Fiji', 'Filipino', 'Finland',
    'Finnish', 'Flemish', 'France', 'French', 'Gabon', 'Galician', 'Gambia',
    'Georgia', 'Georgian', 'German', 'Germany', 'Ghana', 'Ghanaian', 'Greece',
    'Greek', 'Grenada', 'Guatemala', 'Guinea', 'Guinea-Bissau', 'Gujarati', 'Guyana',
    'Haiti', 'Hausa', 'Hawaiian', 'Hebrew', 'Himalaya', 'Himalayan', 'Hindi',
    'Hispanic', 'Honduras', 'Hungarian', 'Hungary', 'Iceland', 'India', 'Indian',
    'Indonesia', 'Iran', 'Iranian', 'Iraq', 'Iraqi', 'Ireland', 'Irish',
    'Israel', 'Israeli', 'Italian', 'Italy', 'Jamaica', 'Japan', 'Japanese',
    'Jordan', 'Jordanian', 'Kannada', 'Kazakh', 'Kazakhstan', 'Kenya', 'Kenyan',
    'Kiribati', 'Korea', 'Korean', 'Kurdish', 'Kuwait', 'Kyrgyzstan', 'Laos',
    'Latin', 'Latvia', 'Latvian', 'Lebanese', 'Lebanon', 'Lesotho', 'Liberia',
    'Libya', 'Liechtenstein', 'Lithuania', 'Lithuanian', 'Luxembourg', 'Madagascar', 'Malawi',
    'Malayalam', 'Malaysia', 'Maldives', 'Mali', 'Malta', 'Maltese', 'Mandarin',
    'Marathi', 'Marshall Islands', 'Mauritania', 'Mauritius', 'Mediterranean', 'Mexican', 'Mexico',
    'Micronesia', 'Moldova', 'Monaco', 'Mongolia', 'Mongolian', 'Montenegro', 'Moroccan',
    'Morocco', 'Mozambique', 'Myanmar', 'Namibia', 'Nauru', 'Nepal', 'Nepalese',
    'Nepali', 'Netherlands', 'New Zealand', 'Nicaragua', 'Niger', 'Nigeria', 'Nigerian',
    'Nordic', 'North Korea', 'North Macedonia', 'Norway', 'Norwegian', 'Oceania', 'Oman',
    'Pacific', 'Pakistan', 'Pakistani', 'Palau', 'Palestine', 'Palestinian', 'Panama',
    'Papua New Guinea', 'Paraguay', 'Persian', 'Peru', 'Peruvian', 'Philippines', 'Poland',
    'Polish', 'Portugal', 'Portuguese', 'Punjabi', 'Qatar', 'Romania', 'Romanian',
    'Russia', 'Russian', 'Rwanda', 'Sahara', 'Saint Kitts and Nevis', 'Saint Lucia', 'Saint Vincent and the Grenadines',
    'Samoa', 'San Marino', 'Sao Tome and Principe', 'Saudi', 'Saudi Arabia', 'Scandinavian', 'Scotland',
    'Scottish', 'Senegal', 'Serbia', 'Serbian', 'Seychelles', 'Sicilian', 'Sierra Leone',
    'Singapore', 'Singaporean', 'Sinhala', 'Slovak', 'Slovakia', 'Slovenia', 'Slovenian',
    'Solomon Islands', 'Somalia', 'South Africa', 'South Korea', 'South Sudan', 'Spain', 'Spanish',
    'Sri Lanka', 'Sri Lankan', 'Sudan', 'Suriname', 'Swahili', 'Sweden', 'Swedish',
    'Swiss', 'Switzerland', 'Syria', 'Syrian', 'Taiwan', 'Taiwanese', 'Tajikistan',
    'Tamil', 'Tanzania', 'Telugu', 'Thai', 'Thailand', 'Tibetan', 'Timor-Leste',
    'Togo', 'Tonga', 'Trinidad and Tobago', 'Tunisia', 'Tunisian', 'Turkey', 'Turkish',
    'Turkmenistan', 'Tuvalu', 'Uganda', 'Ukraine', 'Ukrainian', 'United Arab Emirates', 'United Kingdom',
    'United States', 'Urdu', 'Uruguay', 'Uzbek', 'Uzbekistan', 'Vanuatu', 'Vatican',
    'Venezuela', 'Venezuelan', 'Vietnam', 'Vietnamese', 'Wales', 'Walloon', 'Welsh',
    'Yemen', 'Yoruba', 'Zambia', 'Zimbabwe',

]
PROPER_NAMES: List[str] = [
    'Allen', 'Alzheimer', 'Arnoldi', 'Banach', 'Bayer', 'Bayes',
    'Beltrami', 'Bernoulli', 'Bernstein', 'Bezier', 'Bhattacharyya', 'Boltzmann', 'Boolean', 'Bregman',
    'Brownian', 'Cahn', 'Canny', 'Carlo', 'Cartesian', 'Cauchy', 'Chebyshev', 'Chervonenkis',
    'Cholesky', 'Copernicus', 'Delaunay', 'Dempster', 'Dirichlet', 'Doppler', 'Euclidean', 'Euler',
    'Fokker', 'Fourier', 'Frechet', 'Fredholm', 'Gabor', 'Gauss', 'Gaussian',
    'Gemini', 'Gibbs', 'Gini', 'Golay', 'Grassmann', 'Gumbel', 'Haar', 'Hadamard',
    'Hamilton', 'Hamming', 'Hankel', 'Hastings', 'Hausdorff', 'Hawkes', 'Hebbian', 'Helmholtz',
    'Hermite', 'Hermitian', 'Hessian', 'Hilbert', 'Hinton', 'Hoeffding', 'Hopfield', 'Hough',
    'Hubel', 'Huber', 'Internet', 'Ising', 'Jaccard', 'Jacobi', 'Kalman', 'Kanade',
    'Kantorovich', 'Kendall', 'Kinect', 'Kirchhoff', 'Kolmogorov', 'Krawtchouk', 'Kronecker', 'Krylov',
    'Kullback', 'Lagrange', 'Lagrangian', 'Lanczos', 'Landsat', 'Langevin', 'Laplace', 'Laplacian',
    'Lebesgue', 'Legendre', 'Leibler', 'Levenberg', 'Lipschitz', 'Lucas', 'Lyapunov',
    'Mahalanobis', 'Manhattan', 'Markov', 'Marquardt', 'Matthews', 'Maxwell', 'Minkowski', 'Monge',
    'Monte', 'Mumford', 'Navier', 'Nesterov', 'Neumann', 'Newton', 'Ornstein',
    'Pareto', 'Parkinson', 'Pearson', 'Planck', 'Poisson', 'Polyak', 'Potts', 'Procrustes',
    'Purkinje', 'Rademacher', 'Retinex', 'Riemann', 'Riesz', 'Savitzky', 'Schrodinger', 'Schrödinger', 'Fréchet', 'Bézier', 'Shafer',
    'Shannon', 'Shapley', 'Siamese', 'Sinkhorn', 'Sobel', 'Sobolev', 'Spearman', 'Stackelberg',
    'Stein', 'Stiefel', 'Stockwell', 'Stokes', 'Tchebichef', 'Tikhonov', 'Toeplitz',
    'Turing', 'Uhlenbeck', 'Vandermonde', 'Vapnik', 'Viterbi', 'Volterra', 'Voronoi', 'Wasserstein',
    'Weibull', 'Wiener', 'Wiesel', 'Wishart', 'Zernike', 'Zipf',
]
MULTI_D:      List[str] = ['2D', '2-D', '2D/3D', '3DTV', '3D', '3-D', '5G', '6G']
ALGORITHMS:   List[str] = ['ITS', 'Mamba', 'SAR', 'ToF', 'Vibe', 'Yolo']

# Words that are never abbreviated when building a journal/conference name.
IGNORELIST: List[str] = [
    "of", "and", "in", "at", "on", "the", "&",
    "ab", "um",
]


# Month string-to-literal substitution (bibtexparser would otherwise keep braces)
MONTH_CAPITALISATION: Dict[str, str] = {
    '{jan}': 'Jan', '{feb}': 'Feb', '{mar}': 'Mar', '{apr}': 'Apr',
    '{may}': 'May', '{jun}': 'Jun', '{jul}': 'Jul', '{aug}': 'Aug',
    '{sep}': 'Sep', '{oct}': 'Oct', '{nov}': 'Nov', '{dec}': 'Dec',
    '{january}': 'Jan', '{february}': 'Feb', '{march}': 'Mar', '{april}': 'Apr',
    '{june}': 'Jun', '{july}': 'Jul', 'july': 'Jul', '{august}': 'Aug',
    '{september}': 'Sep', '{october}': 'Oct', '{november}': 'Nov', '{december}': 'Dec',
}

# Misc. string clean-ups applied to the final serialised entry.
FINAL_STRING_FIXES: List[Tuple[str, str]] = [
    ('\\textendash ', '-'),
    ('<title>',       ''),
    ('</title>',      ''),
    ('\u2019',        '\''),             # bad apostrophe
]

# Deterministic field order in the emitted BibTeX record.
BIBTEX_FIELD_ORDER: Tuple[str, ...] = (
    'ENTRYTYPE', 'title', 'author', 'journal', 'booktitle',
    'shortjournalproceedings', 'howpublished', 'series', 'volume', 'number',
    'pages', 'eid', 'month', 'year', 'institution', 'school', 'publisher',
    'eprint', 'address', 'editor', 'keywords', 'fb-version',
    'eprinttype', 'note', 'doi', 'url',
)


# --- Cities (geo.city_string) ------------------------------------------------
# Other names of the cities of strings.bib (the name before the first comma, in
# lowercase letters only): the name of the city in its language, an old name.
CITY_ALIASES: Dict[str, str] = {
    'bengaluru': 'bangalore', 'bombay': 'mumbai', 'madras': 'chennai', 'calcutta': 'kolkata',
    'peking': 'beijing', 'macao': 'macau', 'cracow': 'krakow', 'goteborg': 'gothenburg',
    'marrakesh': 'marrakech', 'torino': 'turin', 'roma': 'rome', 'milano': 'milan',
    'firenze': 'florence', 'venezia': 'venice', 'napoli': 'naples', 'lisboa': 'lisbon',
    'praha': 'prague', 'wien': 'vienna', 'munchen': 'munich', 'muenchen': 'munich',
    'kobenhavn': 'copenhagen', 'bruxelles': 'brussels', 'brussel': 'brussels',
    'bucuresti': 'bucharest', 'sevilla': 'seville', 'denhaag': 'thehague',
    'sgravenhage': 'thehague', 'quebec': 'quebeccity', 'washingtondc': 'washington',
}
# The codes of the states and provinces (USA, Canada, Australia) and other names of
# countries, to tell apart the cities of the same name: "Cambridge, MA, USA".
REGION_NAMES: Dict[str, str] = {
    'al': 'alabama', 'ak': 'alaska', 'az': 'arizona', 'ar': 'arkansas', 'ca': 'california',
    'co': 'colorado', 'ct': 'connecticut', 'de': 'delaware', 'dc': 'districtofcolumbia',
    'fl': 'florida', 'ga': 'georgia', 'hi': 'hawaii', 'id': 'idaho', 'il': 'illinois',
    'in': 'indiana', 'ia': 'iowa', 'ks': 'kansas', 'ky': 'kentucky', 'la': 'louisiana',
    'me': 'maine', 'md': 'maryland', 'ma': 'massachusetts', 'mi': 'michigan',
    'mn': 'minnesota', 'ms': 'mississippi', 'mo': 'missouri', 'mt': 'montana',
    'ne': 'nebraska', 'nv': 'nevada', 'nh': 'newhampshire', 'nj': 'newjersey',
    'nm': 'newmexico', 'ny': 'newyork', 'nc': 'northcarolina', 'nd': 'northdakota',
    'oh': 'ohio', 'ok': 'oklahoma', 'or': 'oregon', 'pa': 'pennsylvania',
    'ri': 'rhodeisland', 'sc': 'southcarolina', 'sd': 'southdakota', 'tn': 'tennessee',
    'tx': 'texas', 'ut': 'utah', 'vt': 'vermont', 'va': 'virginia', 'wa': 'washington',
    'wv': 'westvirginia', 'wi': 'wisconsin', 'wy': 'wyoming',
    'ab': 'alberta', 'bc': 'britishcolumbia', 'mb': 'manitoba', 'nb': 'newbrunswick',
    'nl': 'newfoundlandandlabrador', 'ns': 'novascotia', 'on': 'ontario',
    'pe': 'princeedwardisland', 'qc': 'quebec', 'sk': 'saskatchewan',
    'nsw': 'newsouthwales', 'qld': 'queensland', 'vic': 'victoria', 'tas': 'tasmania',
    'us': 'usa', 'unitedstates': 'usa', 'unitedstatesofamerica': 'usa',
    'uk': 'unitedkingdom', 'greatbritain': 'unitedkingdom', 'gb': 'unitedkingdom',
    # strings.bib: "London, England", "Edinburgh, Scotland"
    'england': 'unitedkingdom', 'scotland': 'unitedkingdom', 'wales': 'unitedkingdom',
    'northernireland': 'unitedkingdom',
}
