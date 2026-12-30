import "./about.css";

type Language = "en" | "hi";

const text: Record<Language, Record<string, string>> = {
  en: {
    eyebrow: "ABOUT THE PROJECT", title: "Smarter Crop Decisions, Better Farming Insights",
    intro: "CropWise AI brings farm information, cited crop guidance and weather data together to help farmers review their options.",
    purpose: "Our Purpose", purposeBody: "Every farm is different. CropWise AI gives farmers a place to enter what they know about their land, compare it with available crop guidance, and see which details still need attention.",
    purposeOne: "Compare farm details with available crop requirements", purposeTwo: "Review farmer-provided soil information and its source context", purposeThree: "Explore weather data for a confirmed place",
    how: "How It Works", stepOneTitle: "Enter farm information", stepOne: "Add a location and any known soil, crop and growing details. Unknown values can be left blank.",
    stepTwoTitle: "Assess crop suitability", stepTwo: "The application compares entered information with the crop guidance currently available and explains matches, differences and missing details.",
    stepThreeTitle: "Explore weather and yield insights", stepThree: "Review Open-Meteo weather for a selected place. Yield work is experimental; an estimate appears only when the backend can return one.",
    technology: "Technology Behind CropWise", knowledgeTitle: "Agricultural knowledge", knowledge: "Crop identities and cited growing guidance are kept as structured project data. Coverage can differ by crop and region.",
    weatherTitle: "Weather data", weather: "Open-Meteo supplies model-based current, forecast and historical reanalysis data. Weather is tied to a confirmed location.",
    processingTitle: "Data processing", processing: "The React frontend sends farm inputs to a Python FastAPI backend, which applies the available assessment rules and returns explanations.",
    learningTitle: "Machine-learning experiments", learning: "Prototype yield models are exploratory and not validated real-world farm-yield predictions.",
    transparency: "Transparency", transparencyBody: "Results depend on the information entered and the sources available for that crop and place. Missing information is shown as missing; it is not treated as proof that a crop is unsuitable.",
    realWeather: "Open-Meteo forecast or historical reanalysis is model data, not a direct reading from the farmer’s field.",
    simulatedWeather: "Seasonal simulated weather is labelled experimental. It is not an observed weather record or a real forecast.",
    modelResults: "Machine-learning outputs are experimental and must not be read as proven real-world accuracy.",
    project: "Project Information", projectBody: "CropWise AI is a learning and agricultural decision-support project. It helps organize available evidence and explain its limits; it does not replace local agricultural advice or field measurements.",
    pilot: "India-wide coverage", noClaims: "No organization, certification or farmer-impact claims are made.",
  },
  hi: {
    eyebrow: "परियोजना के बारे में", title: "फसल के बेहतर फैसले, खेती की उपयोगी जानकारी",
    intro: "CropWise AI खेत की जानकारी, स्रोत सहित फसल मार्गदर्शन और मौसम डेटा को साथ रखकर विकल्प समझने में मदद करता है।",
    purpose: "हमारा उद्देश्य", purposeBody: "हर खेत अलग होता है। CropWise AI में किसान अपनी ज़मीन की ज्ञात जानकारी दे सकते हैं, उपलब्ध फसल मार्गदर्शन से तुलना कर सकते हैं और देख सकते हैं कि कौन-सी जानकारी अभी बाकी है।",
    purposeOne: "खेत की जानकारी की उपलब्ध फसल आवश्यकताओं से तुलना", purposeTwo: "किसान द्वारा दी मिट्टी जानकारी और उसका स्रोत संदर्भ देखना", purposeThree: "पुष्टि किए स्थान के लिए मौसम डेटा देखना",
    how: "यह कैसे काम करता है", stepOneTitle: "खेत की जानकारी दें", stepOne: "स्थान और ज्ञात मिट्टी, फसल तथा खेती की जानकारी भरें। अज्ञात मान खाली छोड़े जा सकते हैं।",
    stepTwoTitle: "फसल उपयुक्तता देखें", stepTwo: "ऐप भरी जानकारी की उपलब्ध फसल मार्गदर्शन से तुलना करता है और मेल, अंतर तथा बाकी जानकारी बताता है।",
    stepThreeTitle: "मौसम और उपज जानकारी देखें", stepThree: "चुने स्थान के लिए Open-Meteo मौसम देखें। उपज मॉडल प्रयोगात्मक हैं; अनुमान तभी दिखता है जब बैकएंड उसे दे सके।",
    technology: "CropWise के पीछे की तकनीक", knowledgeTitle: "कृषि जानकारी", knowledge: "फसल की पहचान और स्रोत सहित मार्गदर्शन परियोजना डेटा में रखा जाता है। जानकारी हर फसल और क्षेत्र के लिए समान नहीं है।",
    weatherTitle: "मौसम डेटा", weather: "Open-Meteo मॉडल आधारित वर्तमान, पूर्वानुमान और ऐतिहासिक पुनर्विश्लेषण डेटा देता है। मौसम पुष्टि किए स्थान से जुड़ा होता है।",
    processingTitle: "डेटा प्रक्रिया", processing: "React फ्रंटएंड खेत की जानकारी Python FastAPI बैकएंड को भेजता है। बैकएंड उपलब्ध आकलन नियमों से तुलना कर समझाने वाले परिणाम लौटाता है।",
    learningTitle: "मशीन-लर्निंग प्रयोग", learning: "प्रारंभिक उपज मॉडल प्रयोगात्मक हैं और सत्यापित खेत-उपज पूर्वानुमान नहीं हैं।",
    transparency: "पारदर्शिता", transparencyBody: "परिणाम भरी जानकारी और फसल व स्थान के लिए उपलब्ध स्रोतों पर निर्भर हैं। अधूरी जानकारी को अधूरा ही दिखाया जाता है; इसे फसल अनुपयुक्त होने का प्रमाण नहीं माना जाता।",
    realWeather: "Open-Meteo पूर्वानुमान या ऐतिहासिक पुनर्विश्लेषण मॉडल डेटा है, किसान के खेत का सीधा माप नहीं।",
    simulatedWeather: "सिम्युलेटेड मौसमी मौसम को प्रयोगात्मक कहा जाता है। यह वास्तविक मौसम रिकॉर्ड या वास्तविक पूर्वानुमान नहीं है।",
    modelResults: "मशीन-लर्निंग परिणाम प्रयोगात्मक हैं और इन्हें वास्तविक दुनिया की सिद्ध सटीकता नहीं मानना चाहिए।",
    project: "परियोजना जानकारी", projectBody: "CropWise AI सीखने और कृषि निर्णय सहायता के लिए बनाई गई परियोजना है। यह उपलब्ध साक्ष्य को व्यवस्थित कर उसकी सीमाएँ समझाती है; यह स्थानीय कृषि सलाह या खेत के माप का विकल्प नहीं है।",
    pilot: "पूरे भारत के लिए कवरेज", noClaims: "किसी संस्था, प्रमाणपत्र या किसान प्रभाव का दावा नहीं किया जाता।",
  },
};

function FieldIllustration() {
  return <svg className="about-field-illustration" viewBox="0 0 560 270" role="img" aria-label="Illustration of green agricultural fields under the sun">
    <defs><linearGradient id="aboutSky" x1="0" x2="0" y1="0" y2="1"><stop stopColor="#eff8e9"/><stop offset="1" stopColor="#d9ebd1"/></linearGradient><linearGradient id="aboutField" x1="0" x2="1" y1="0" y2="1"><stop stopColor="#75a56e"/><stop offset="1" stopColor="#2c714b"/></linearGradient></defs>
    <rect width="560" height="270" rx="24" fill="url(#aboutSky)"/><circle cx="438" cy="70" r="34" fill="#e8c76e" opacity=".9"/>
    <path d="M0 160 Q110 105 210 154 T420 145 T560 134 V270 H0Z" fill="#b7d2a9"/><path d="M0 181 Q125 129 236 175 T440 163 T560 154 V270 H0Z" fill="#84b47a"/>
    <path d="M0 202 Q135 158 264 193 T475 181 T560 177 V270 H0Z" fill="url(#aboutField)"/>
    <path d="M-20 273 Q120 202 289 182 M75 285 Q193 220 324 188 M208 286 Q292 229 374 194 M341 284 Q403 237 434 198 M470 284 Q495 236 492 194" fill="none" stroke="#d9e9c7" strokeWidth="5" opacity=".8"/>
    <g fill="#f5f5dd" opacity=".85"><circle cx="106" cy="80" r="3"/><circle cx="133" cy="104" r="2"/><circle cx="185" cy="65" r="2"/><circle cx="370" cy="109" r="3"/></g>
    <path d="M262 193c-1-23 2-38 2-56m0 25c-16-4-22-12-25-21 14 0 23 5 26 17m0-5c3-15 13-23 25-25-2 13-9 23-25 29" fill="none" stroke="#245e3d" strokeLinecap="round" strokeLinejoin="round" strokeWidth="6"/>
  </svg>;
}

export function AboutCropWise({ language }: { language: Language }) {
  const t = text[language];
  const steps = [
    { number: "01", icon: "⌖", title: t.stepOneTitle, body: t.stepOne },
    { number: "02", icon: "✳", title: t.stepTwoTitle, body: t.stepTwo },
    { number: "03", icon: "☼", title: t.stepThreeTitle, body: t.stepThree },
  ];
  const technology = [
    { icon: "▤", title: t.knowledgeTitle, body: t.knowledge },
    { icon: "☁", title: t.weatherTitle, body: t.weather },
    { icon: "⇄", title: t.processingTitle, body: t.processing },
    { icon: "⌁", title: t.learningTitle, body: t.learning },
  ];
  return <section id="about-cropwise" className="about-page" aria-labelledby="about-title">
    <header className="about-hero"><div className="about-hero-copy"><span className="about-eyebrow">{t.eyebrow} · CROPWISE AI</span><h2 id="about-title">{t.title}</h2><p>{t.intro}</p><a href="#farmer-workflow" className="about-cta">{language === "en" ? "Explore a crop assessment" : "फसल आकलन देखें"}<span aria-hidden="true"> ↗</span></a></div><FieldIllustration/></header>
    <section className="about-purpose"><div className="about-section-heading"><span className="about-section-icon">✳</span><div><span className="about-eyebrow">WHY CROPWISE</span><h3>{t.purpose}</h3></div></div><p>{t.purposeBody}</p><div className="about-purpose-points"><span>✓ {t.purposeOne}</span><span>✓ {t.purposeTwo}</span><span>✓ {t.purposeThree}</span></div></section>
    <section className="about-how"><div className="about-section-heading"><span className="about-section-icon">→</span><div><span className="about-eyebrow">A SIMPLE FLOW</span><h3>{t.how}</h3></div></div><div className="about-step-grid">{steps.map((step) => <article className="about-step-card" key={step.number}><div className="about-step-top"><span className="about-step-icon">{step.icon}</span><span>{step.number}</span></div><h4>{step.title}</h4><p>{step.body}</p></article>)}</div></section>
    <section className="about-technology"><div className="about-section-heading"><span className="about-section-icon">⌘</span><div><span className="about-eyebrow">BUILT FROM PROJECT COMPONENTS</span><h3>{t.technology}</h3></div></div><div className="about-tech-grid">{technology.map((item) => <article key={item.title} className="about-tech-card"><span aria-hidden="true">{item.icon}</span><h4>{item.title}</h4><p>{item.body}</p></article>)}</div></section>
    <section className="about-transparency"><div className="about-section-heading"><span className="about-section-icon">i</span><div><span className="about-eyebrow">CLEAR LIMITS</span><h3>{t.transparency}</h3></div></div><p>{t.transparencyBody}</p><ul><li>{t.realWeather}</li><li>{t.simulatedWeather}</li><li>{t.modelResults}</li></ul></section>
    <footer className="about-project"><div><span className="about-eyebrow">CROPWISE AI</span><h3>{t.project}</h3><p>{t.projectBody}</p></div><div className="about-project-meta"><span className="about-region-pill">{t.pilot}</span><small>{t.noClaims}</small></div></footer>
  </section>;
}
