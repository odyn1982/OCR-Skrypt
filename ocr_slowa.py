"""Listy wyrazów i zamian używane przez korektę. Same dane, bez logiki."""

ZE_CLAUSE_NEXT_WORDS = (
    "już", "nie", "jest", "są", "był", "była", "było", "były", "będzie", "będą",
    "można", "może", "mogą", "należy", "trzeba", "warto", "w", "na", "do", "o",
    "od", "po", "pod", "nad", "przed", "między", "bez", "za", "u", "przy", "przez", "dla", "ani", "to", "ten", "ta", "te", "tu",
    "tam", "właśnie", "również", "także", "nawet", "często", "zawsze", "nigdy",
    "każdy", "każda", "każde", "jeśli", "jeżeli", "gdy", "ponieważ", "jednak",
    "natomiast", "wówczas", "wtedy", "dopiero", "im", "co", "kto", "jak", "gdzie",
    "kiedy", "dlaczego", "tylko", "zarówno", "wszystkie", "wszyscy", "wielu",
    "wiele", "żaden", "żadna", "żadne", "zbyt", "bardzo", "bardziej", "najbardziej",
    "ich", "jego", "jej", "oni", "one", "my", "wy", "on", "ona", "ono",
)


OCR_DISAMBIG_EXACT = {
    "tepiej": "lepiej",
    "Tepiej": "Lepiej",
    "Najsw": "Najśw",
}


SEPARATE_WORDS = {
    "jest", "są", "był", "była", "było", "były", "nie", "się", "już",
    "też", "więc", "oraz", "lub", "albo", "ale", "lecz", "że", "iż",
    "gdy", "jak", "jako", "przez", "przed", "przy", "nad", "pod", "dla",
    "bez", "od", "do", "po", "za", "ze", "na", "we",
}


BRACKET_PREFIXES = {
    "nie", "współ", "bez", "przed", "przy", "prze", "pod", "nad", "ponad", "roz", "wy", "za", "do", "od", "po",
    "na", "o", "u", "w", "z", "s", "re", "de", "pra", "anty", "auto", "pseudo", "samo", "neo", "post",
}


FOREIGN_DIAC_MAP = str.maketrans({
    "à": "a", "á": "a", "â": "a", "ã": "a", "ä": "a", "å": "a", "ā": "a", "ă": "a",
    "À": "A", "Á": "A", "Â": "A", "Ã": "A", "Ä": "A", "Å": "A", "Ā": "A", "Ă": "A",
    "è": "e", "é": "e", "ê": "e", "ë": "e", "ē": "e", "ĕ": "e", "ė": "e", "ě": "e",
    "È": "E", "É": "E", "Ê": "E", "Ë": "E", "Ē": "E", "Ĕ": "E", "Ė": "E", "Ě": "E",
    "ì": "i", "í": "i", "î": "i", "ï": "i", "ĩ": "i", "ī": "i", "ĭ": "i", "ı": "i",
    "Ì": "I", "Í": "I", "Î": "I", "Ï": "I", "Ĩ": "I", "Ī": "I", "Ĭ": "I",
    "ò": "o", "ô": "o", "õ": "o", "ö": "o", "ø": "o", "ō": "o", "ŏ": "o", "ő": "o",
    "Ò": "O", "Ô": "O", "Õ": "O", "Ö": "O", "Ø": "O", "Ō": "O", "Ŏ": "O", "Ő": "O",
    "ù": "u", "ú": "u", "û": "u", "ü": "u", "ũ": "u", "ū": "u", "ŭ": "u", "ů": "u", "ű": "u",
    "Ù": "U", "Ú": "U", "Û": "U", "Ü": "U", "Ũ": "U", "Ū": "U", "Ŭ": "U", "Ů": "U", "Ű": "U",
    "ý": "y", "ÿ": "y", "Ý": "Y", "Ÿ": "Y",
    "č": "c", "ç": "c", "Č": "C", "Ç": "C",
    "ď": "d", "Ď": "D",
    "ň": "n", "ñ": "n", "Ň": "N", "Ñ": "N",
    "ř": "r", "Ř": "R",
    "š": "s", "Š": "S",
    "ť": "t", "Ť": "T",
    "ž": "z", "Ž": "Z",
})


PROTECTED_ABBREVS = {
    "wg", "np", "nr", "itd", "itp", "tzw", "tj", "tzn", "pt", "im", "ul", "al",
    "dr", "prof", "mgr", "inż", "hab", "red", "wyd", "rozdz", "tabl", "tab",
    "rys", "str", "ok", "mln", "tys", "mld", "proc", "godz", "min", "sek",
    "cdn", "por", "zob", "cyt", "art", "ust", "pkt", "poz", "ss", "vol", "no",
    "pp", "ed", "edit", "ibidem", "op", "cit", "et", "vs", "ex", "post", "ante",
}


RULES_TIER_A = {
    "q": [("ą", 0.30)],
    "l": [("ł", 0.48)],
    "a": [("ą", 0.65)],
    "e": [("ę", 0.65)],
    "c": [("ć", 0.65)],
    "n": [("ń", 0.65)],
    "o": [("ó", 0.65)],
    "s": [("ś", 0.65)],
    "z": [("ż", 0.65), ("ź", 0.70)],
    "ż": [("ź", 0.58), ("z", 0.85)],
    "ź": [("ż", 0.58), ("z", 0.85)],
    "ą": [("a", 0.85)],
    "ć": [("c", 0.85)],
    "ę": [("e", 0.85)],
    "ł": [("l", 0.82)],
    "ń": [("n", 0.85)],
    "ó": [("o", 0.85)],
    "ś": [("s", 0.85)],
}


RULES_TIER_B_1 = {
    "l": [("t", 0.88), ("i", 0.92), ("f", 1.02)],
    "t": [("l", 0.92), ("ł", 0.96), ("f", 1.05)],
    "i": [("l", 0.95), ("ł", 0.95), ("t", 1.02), ("j", 1.05)],
    "j": [("i", 0.88), ("l", 1.05)],
    "f": [("t", 1.02), ("l", 1.05)],
    "n": [("m", 1.02), ("u", 1.15)],
    "m": [("n", 1.08)],
    "c": [("e", 1.12), ("o", 1.15)],
    "e": [("c", 1.12), ("o", 1.18)],
    "o": [("c", 1.15), ("e", 1.18)],
    "u": [("n", 1.15)],
    "h": [("b", 1.15)],
    "d": [("a", 1.18)],
}


RULES_TIER_B_2 = {
    "hu": [("łu", 0.50)],
    "rn": [("m", 0.88)],
    "in": [("m", 0.92)],
    "ni": [("m", 0.94)],
    "nn": [("m", 1.00)],
    "ri": [("n", 1.02)],
    "cl": [("d", 1.02)],
    "vv": [("w", 0.98)],
    "ii": [("u", 1.05), ("n", 1.08)],
    "m":  [("rn", 1.12), ("in", 1.14), ("ni", 1.14)],
}


# Częste słowa funkcyjne innych języków, które nie są polskimi wyrazami.
FOREIGN_WORDS = set((
    "the of and for with from der die das und von zur zum dem für les le des du aux une dans di della dei del").split())


# Rdzen najczestszych polskich slow i odmian (Tier 1 = bardzo czeste ogolnopolskie, Tier 2 = czeste naukowe/ekonomiczne)
# Zapobiega wybieraniu rzadkich wyrazow ze slownika (np. "tępiej" zamiast "lepiej", "przemyśl" zamiast "przemysł").
POLISH_FREQ_T1 = {
    "jest", "nie", "się", "tak", "ale", "czy", "już", "tylko", "może", "można", "należy",
    "trzeba", "warto", "bardzo", "bardziej", "najbardziej", "lepiej", "najlepiej", "gorzej",
    "więcej", "najwięcej", "mniej", "najmniej", "mało", "dużo", "wiele", "wielu", "wieloma",
    "również", "także", "jednak", "jednakże", "natomiast", "ponieważ", "dlatego", "zatem",
    "więc", "wtedy", "wówczas", "zawsze", "często", "rzadko", "czasem", "nigdy", "właśnie",
    "zarówno", "pomiędzy", "między", "przez", "przed", "przy", "nad", "pod", "wobec", "według",
    "wśród", "wokół", "podczas", "poprzez", "mimo", "pomimo", "zamiast", "oprócz", "ponad",
    "który", "która", "które", "którego", "której", "którym", "których", "którymi", "którą", "którzy",
    "każdy", "każda", "każde", "każdego", "każdej", "każdym", "wszystko", "wszyscy",
    "wszystkie", "wszystkich", "wszystkim", "wszystkimi", "żaden", "żadna", "żadne", "żadnego", "żadnej",
    "taki", "taka", "takie", "takiego", "takiej", "takim", "takich", "taką", "sam", "sama", "samo",
    "samego", "samej", "samym", "samych", "inny", "inna", "inne", "innego", "innej", "innym", "innych",
    "nowy", "nowa", "nowe", "nowego", "nowej", "nowym", "nowych", "stary", "stara", "stare",
    "dobry", "dobra", "dobre", "dobrego", "dobrej", "dobrym", "dobrych", "zły", "zła", "złe",
    "duży", "duża", "duże", "dużego", "dużej", "dużym", "dużych", "mały", "mała", "małe", "małego", "małej",
    "wysoki", "wysoka", "wysokie", "wysokiego", "wysokim", "wysokich", "niski", "niska", "niskie",
    "szeroki", "szeroka", "szerokie", "szerokim", "wąski", "wielki", "wielka", "wielkie",
    "pełny", "pełna", "pełne", "pełnego", "pełnej", "pełnym", "pełnych", "zupełny", "zupełna", "zupełne",
    "cały", "cała", "całe", "całego", "całej", "całym", "całych", "całkowicie", "całkowity", "całkowita",
    "słaby", "słaba", "słabe", "słabego", "słabej", "słabym", "silny", "silna", "silne", "silnym",
    "stały", "stała", "stałe", "stałego", "stałej", "stałym", "stałych", "ciągły", "ciągła", "ciągłe",
    "główny", "główna", "główne", "głównego", "głównej", "głównym", "głównych", "głównie",
    "własny", "własna", "własne", "własnego", "własnej", "własnym", "własnych",
    "wspólny", "wspólna", "wspólne", "wspólnego", "wspólnej", "wspólnym", "wspólnych",
    "ogólny", "ogólna", "ogólne", "ogólnego", "ogólnej", "ogólnym", "ogólnych", "ogólnie",
    "szczególny", "szczególna", "szczególne", "szczególnie", "ściśle", "ścisły", "ścisła", "ścisłe",
    "bliski", "bliska", "bliskie", "zbliżony", "zbliżona", "zbliżone", "daleki", "daleko", "dalszy", "dalsze",
    "szybki", "szybka", "szybkie", "szybko", "wolny", "wolna", "wolne", "trudny", "trudna", "trudne",
    "prosty", "prosta", "proste", "łatwy", "łatwa", "łatwe", "łatwo", "ważny", "ważna", "ważne",
    "istotny", "istotna", "istotne", "istotnych", "konieczny", "konieczna", "konieczne",
    "możliwy", "możliwa", "możliwe", "niemożliwe", "prawdziwy", "słuszny", "słuszna", "słuszne", "słuszności",
    "był", "była", "było", "były", "byli", "być", "będzie", "będą", "będąc", "byłoby", "byłaby",
    "miał", "miała", "miało", "miały", "mieli", "mieć", "ma", "mają", "mając",
    "mógł", "mogła", "mogło", "mogły", "mogli", "móc", "mogą", "mogące",
    "musi", "muszą", "musiał", "musiała", "musiały", "powinien", "powinna", "powinno", "powinny",
    "chce", "chcą", "chciał", "chciała", "chęć", "wie", "wiedzą", "wiedział", "zna", "znają", "znany",
    "daje", "dają", "dał", "dała", "dało", "dawało", "dawała", "dawały", "dawać",
    "staje", "stają", "stał", "stało", "stali", "został", "została", "zostało", "zostały", "zostanie",
    "okazał", "okazała", "okazało", "okazały", "wykazywał", "wykazywała", "wykazywały",
    "stwierdził", "stwierdziła", "stwierdziło", "stwierdzili", "potwierdził", "potwierdziła", "potwierdziły",
    "przeprowadził", "przeprowadziła", "przeprowadziłem", "przeprowadzonych",
    "przeanalizował", "sformułował", "sformułowała", "określił", "określiła", "określili", "określone", "określonych",
    "występuje", "występują", "następuje", "następują", "funkcjonuje", "obejmuje", "umożliwia", "powoduje",
    "decyduje", "ogłasza", "przekonuje", "przedstawia", "zachęca", "uzyskuje", "określa", "wzywa", "zezwala",
    "działa", "działają", "działać", "działania", "działaniu", "działanie", "współdziałania", "współdziałanie",
    "pracuje", "pracują", "pracujących", "pracy", "praca", "pracę", "pracownik", "pracownika", "pracowników", "pracownicy",
    "człowiek", "człowieka", "ludzie", "ludzi", "ludziom", "ludźmi", "osoba", "osoby", "osobie", "osób",
    "czas", "czasu", "czasie", "rok", "roku", "lat", "lata", "latach", "dzień", "dnia",
    "miejsce", "miejsca", "miejscu", "sposób", "sposobu", "sposobie", "cel", "celu", "cele", "celów",
    "wynik", "wyniku", "wyniki", "wyników", "skutek", "skutki", "przyczyna", "przyczyny", "powód", "powodu",
    "wpływ", "wpływu", "wpływem", "znaczenie", "znaczenia", "rola", "roli", "rolę", "wartość", "wartości",
    "poziom", "poziomu", "poziomie", "stopień", "stopnia", "stopniu", "stopniem", "zakres", "zakresu", "zakresie",
    "stan", "stanu", "stanie", "sytuacja", "sytuacji", "sytuację", "warunki", "warunków", "warunkach",
    "problem", "problemu", "problemy", "problemów", "zadanie", "zadania", "zadań", "sprawa", "sprawy",
    "decyzja", "decyzji", "decyzję", "decyzje", "decyzjach", "decyzjami", "wybór", "wyboru",
    "podstawa", "podstawy", "podstawie", "podstawę", "podstawą", "podstawowe", "podstawowych", "podstawowy",
    "zasada", "zasady", "zasad", "zasadą", "reguła", "reguły", "norma", "normy", "prawo", "prawa",
    "forma", "formy", "formie", "kształt", "rodzaj", "rodzaju", "typ", "typu", "styl", "stylu", "style", "stylów",
    "system", "systemu", "systemie", "systemy", "systemów", "struktura", "struktury", "strukturę", "strukturą",
    "proces", "procesu", "procesie", "procesy", "procesów", "metoda", "metody", "metod", "metodą",
    "środek", "środka", "środki", "środków", "narzędzie", "narzędzia", "element", "elementy", "elementów",
    "część", "części", "całość", "całości", "grupa", "grupy", "grupie", "zespół", "zespołu", "zespoły", "zespołów",
    "organizacja", "organizacji", "organizację", "organizacją", "organizacje", "organizacyjny", "organizacyjna", "organizacyjne", "organizacyjnego", "organizacyjnej",
    "zarządzanie", "zarządzania", "zarządzaniu", "zarządzaniem", "kierowanie", "kierowania", "kierowaniu",
    "kierownik", "kierownika", "kierownicy", "kierowników", "kierownictwo", "kierownictwa",
    "dyrektor", "dyrektora", "dyrektorowi", "dyrektorów", "dyrekcja", "dyrekcji",
    "przełożony", "przełożonego", "przełożonych", "podwładny", "podwładnego", "podwładni", "podwładnych", "podwładnym",
    "przedsiębiorstwo", "przedsiębiorstwa", "przedsiębiorstwie", "przedsiębiorstw", "przedsiębiorstwach", "przedsiębiorstwami",
    "firma", "firmy", "firmie", "zakład", "zakładu", "oddział", "oddziału", "oddziałów", "oddziałach",
    "przemysł", "przemysłu", "przemyśle", "przemysłowy", "gospodarka", "gospodarki", "rynek", "rynku", "rynkowej",
    "produkcja", "produkcji", "produkcję", "produkcyjnej", "usługi", "usług", "handel", "handlu",
    "informacja", "informacji", "informację", "informacje", "wiedza", "wiedzy", "wiedzę", "nauka", "nauki",
    "badanie", "badania", "badań", "teoria", "teorii", "praktyka", "praktyki", "praktyce", "praktycznych",
    "analiza", "analizy", "ocena", "oceny", "oceną", "opinia", "opinii", "opinię", "opinie", "zdanie", "zdaniem",
    "pomysł", "pomysłu", "pomysły", "pomysłów", "inicjatywa", "inicjatywy", "wyobraźnia", "wyobraźni",
    "zaufanie", "zaufania", "zaufaniem", "dbałość", "dbałości", "sprawność", "sprawności", "efektywność", "efektywności",
    "jakość", "jakości", "ilość", "ilości", "wielkość", "wielkości", "koszt", "koszty", "kosztów", "zysk", "zysku", "zyskiem",
    "kontrola", "kontroli", "plan", "planu", "plany", "planów", "planowanie", "planowania", "procedura", "procedury",
    "wymiana", "wymiany", "zmiana", "zmiany", "zmianie", "zmian", "rozwój", "rozwoju", "postęp", "postępu",
    "źródło", "źródła", "źródeł", "przykład", "przykładu", "przykładem", "tabela", "tabeli", "rysunek", "schemat",
    "rozdział", "rozdziału", "strona", "strony", "stosunek", "stosunku", "stosunki", "stosunków",
    "odpowiedzialność", "odpowiedzialności", "swoboda", "swobody", "wolność", "władza", "władzy",
    "atmosfera", "atmosfery", "atmosferę", "solidarność", "solidarności", "motywacja", "motywacji", "motywacyjny",
    "nagroda", "nagrody", "nagradzanie", "premiowanie", "premiowania", "sankcja", "sankcje", "sankcjami", "strach",
    "mechanizm", "mechanizmu", "mechanizmy", "mechanizmów", "mechanizmem", "hierarchia", "hierarchii", "hierarchie",
    "środowisko", "środowiska", "otoczenie", "otoczenia", "kierunek", "kierunku", "kierunkach",
    "wewnętrzny", "wewnętrzna", "wewnętrzne", "wewnętrznego", "wewnętrznej", "wewnętrznym",
    "zewnętrzny", "zewnętrzna", "zewnętrzne", "zewnętrznego", "zewnętrznej", "zewnętrznym",
    "jednostka", "jednostki", "ekipa", "ekipy", "komórka", "komórki", "stanowisko", "stanowiska", "stanowisk",
    "technologia", "technologii", "techniczny", "techniczna", "techniczne", "elektroniczny",
    "społeczny", "społeczna", "społeczne", "społecznego", "społecznej", "ekonomiczny", "ekonomiczna", "ekonomiczne",
    "polityczny", "polityczna", "polityczne", "historyczny", "teoretyczny", "teoretyczna", "polski", "polskim", "polskiej",
}


POLISH_FREQ_T2 = {
    "autokratyczny", "autokratyczna", "autokratyczne", "partycypacja", "partycypacji",
    "partycypacyjny", "partycypacyjna", "partycypacyjne", "partycypacyjnego",
    "konsultacja", "konsultacji", "konsultacją", "konsultacyjny", "konsultacyjnym", "konsultowane",
    "decentralizacja", "decentralizacją", "centralizacja", "scentralizowania", "zcentralizowaną",
    "sformalizowania", "sformalizowaną", "zróżnicowania", "zróżnicowanie", "zróżnicowaną",
    "integracja", "integracji", "integrująca", "integrującym", "koordynatorzy", "koordynacja",
    "demokratyzacja", "demokratyzacji", "paternalistyczna", "paternalistyczny", "życzliwy",
    "mechanistyczny", "organiczny", "plastycznie", "plastycznego", "spożywczego", "kontenerów",
    "wertykalną", "horyzontalną", "pionowym", "poziomym", "ukośnym", "międzyfunkcyjna", "międzyfunkcyjne",
    "indywidualnej", "indywidualni", "indywidualne", "kompetencji", "instrukcje", "precyzyjne", "precyzji",
    "okazjonalne", "okazyjne", "dystansem", "serdeczne", "sugestie", "sugestię", "akceptuje",
    "nastawienia", "operacyjnych", "banku", "narodowym", "tezę", "dyrektyw", "brytyjskich",
    "wyszczególnienie", "marketing", "marketingu", "niepewnego", "niepewny", "pewny", "pewnego",
    "konkurencyjna", "niestabilnego", "ustabilizowanej", "nieustabilizowanego", "zmiennego",
    "giętkość", "prostota", "podatnej", "przedefiniować", "dostosowany", "dostosowując",
    "narażania", "zatajenia", "odmiennej", "przeciwstawić", "przeważy", "odwagę", "propozycji",
    "rozwiązanie", "zagadnienie", "wyróżnia", "zależności", "zależna", "mierzona", "netto",
    "kierowniczych", "skoncentrowane", "personel", "personelu", "postawa", "średni", "średnia",
}
