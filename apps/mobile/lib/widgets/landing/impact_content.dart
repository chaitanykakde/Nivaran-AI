/// Landing-page editorial copy only. These scenarios are illustrations, not case records.
class CivicText {
  const CivicText(this.en, this.hi, this.mr);
  final String en;
  final String hi;
  final String mr;
  String inLanguage(String code) =>
      switch (code) { 'hi' => hi, 'mr' => mr, _ => en };
}

class CivicStory {
  const CivicStory(
      {required this.id,
      required this.title,
      required this.team,
      required this.before,
      required this.after,
      required this.impact,
      required this.report});
  final String id;
  final CivicText title;
  final CivicText team;
  final CivicText before;
  final CivicText after;
  final CivicText impact;
  final CivicText report;
  String get image => 'assets/impact-$id.jpg';
}

const civicStories = [
  CivicStory(
    id: 'road',
    title: CivicText('A safer journey, every day.', 'हर दिन, एक सुरक्षित सफ़र।',
        'दररोजचा प्रवास, अधिक सुरक्षित.'),
    team: CivicText('Roads & public works', 'सड़क और सार्वजनिक निर्माण',
        'रस्ते व सार्वजनिक बांधकाम'),
    before: CivicText(
        'A pothole puts everyday journeys at risk.',
        'गड्ढे से रोज़ के सफ़र में खतरा।',
        'खड्ड्यामुळे रोजच्या प्रवासात धोका.'),
    after: CivicText(
        'A repaired surface makes the lane safer.',
        'मरम्मत के बाद अधिक सुरक्षित सड़क।',
        'दुरुस्त रस्त्यामुळे अधिक सुरक्षित वाट.'),
    impact: CivicText(
        'Safer school runs. Easier commutes. One less hazard for your neighbours.',
        'स्कूल का रास्ता और रोज़ का सफ़र सुरक्षित। पड़ोस के लिए एक खतरा कम।',
        'शाळेची वाट आणि रोजचा प्रवास सुरक्षित. शेजाऱ्यांसाठी एक अडथळा कमी.'),
    report: CivicText(
        'Share the road name, nearest landmark and the damaged spot.',
        'सड़क का नाम, पास की पहचान और खराब जगह बताएँ।',
        'रस्त्याचे नाव, जवळची खूण आणि खराब झालेली जागा सांगा.'),
  ),
  CivicStory(
    id: 'water',
    title: CivicText('Every drop deserves care.', 'हर बूँद की कद्र।',
        'प्रत्येक थेंब मोलाचा.'),
    team: CivicText('Water supply', 'जल आपूर्ति', 'पाणीपुरवठा'),
    before: CivicText('A leaking pipe wastes precious water.',
        'लीक पाइप से पानी की बर्बादी।', 'गळणाऱ्या नळामुळे पाण्याची नासाडी.'),
    after: CivicText('A repaired connection prevents the leak.',
        'दुरुस्त कनेक्शन से रिसाव बंद।', 'जोडणी दुरुस्त झाल्याने गळती थांबते.'),
    impact: CivicText(
        'A small report can protect a shared resource and keep the street dry.',
        'एक छोटी शिकायत साझा पानी बचा सकती है और सड़क सूखी रख सकती है।',
        'एक छोटी तक्रार सामायिक पाणी वाचवू शकते आणि रस्ता कोरडा ठेवू शकते.'),
    report: CivicText(
        'Describe the leak and give the pipe or street location.',
        'रिसाव और पाइप या सड़क की जगह बताएँ।',
        'गळतीचे वर्णन आणि पाइप किंवा रस्त्याचे ठिकाण द्या.'),
  ),
  CivicStory(
    id: 'waste',
    title: CivicText('A cleaner corner for everyone.',
        'सभी के लिए स्वच्छ परिसर।', 'सर्वांसाठी स्वच्छ परिसर.'),
    team: CivicText('Solid waste & sanitation', 'कचरा प्रबंधन और स्वच्छता',
        'घनकचरा व स्वच्छता'),
    before: CivicText(
        'Uncollected waste spills into a shared space.',
        'न उठाया कचरा सार्वजनिक जगह पर फैलता है।',
        'न उचललेला कचरा सार्वजनिक जागेत पसरतो.'),
    after: CivicText(
        'A cleared collection point restores the space.',
        'साफ संग्रह स्थल से परिसर फिर उपयोगी।',
        'संकलनस्थळ स्वच्छ झाल्याने परिसर मोकळा.'),
    impact: CivicText(
        'Cleaner surroundings begin with people who notice and teams who act.',
        'स्वच्छता की शुरुआत ध्यान देने वाले नागरिकों और काम करने वाली टीमों से होती है।',
        'जागरूक नागरिक आणि कृती करणाऱ्या पथकांमुळे परिसर स्वच्छ होतो.'),
    report: CivicText(
        'Identify the collection point and mention missed pickups.',
        'कचरा संग्रह स्थल और छूटी हुई सफाई बताएँ।',
        'कचरा संकलनाचे ठिकाण व न झालेली उचल सांगा.'),
  ),
  CivicStory(
    id: 'drain',
    title: CivicText('Clear drains. Healthier streets.',
        'साफ नालियाँ। स्वस्थ गलियाँ।', 'मोकळ्या नाल्या. निरोगी परिसर.'),
    team: CivicText('Drainage & sanitation', 'जल निकासी और स्वच्छता',
        'जलनिस्सारण व स्वच्छता'),
    before: CivicText('A blocked drain leaves water standing.',
        'बंद नाली से पानी जमा होता है।', 'नाली तुंबल्यामुळे पाणी साचते.'),
    after: CivicText(
        'A cleared drain lets water flow again.',
        'साफ नाली में पानी फिर बहता है।',
        'नाली स्वच्छ झाल्याने पाणी पुन्हा वाहते.'),
    impact: CivicText(
        'Reporting a blockage can help prevent waterlogging and protect nearby homes.',
        'रुकावट की सूचना जलभराव रोकने और आसपास के घरों की सुरक्षा में मदद कर सकती है।',
        'अडथळ्याची माहिती दिल्याने पाणी साचणे टाळण्यास व जवळची घरे सुरक्षित ठेवण्यास मदत होऊ शकते.'),
    report: CivicText(
        'Mark the blocked stretch and mention overflow or stagnant water.',
        'बंद हिस्से की जगह और बहाव या जमा पानी बताएँ।',
        'तुंबलेल्या भागाचे ठिकाण व ओसंडणारे किंवा साचलेले पाणी सांगा.'),
  ),
  CivicStory(
    id: 'light',
    title: CivicText('Bring your street back to light.',
        'अपनी गली में फिर रोशनी लाएँ।', 'आपल्या रस्त्यावर पुन्हा उजेड.'),
    team: CivicText('Street lighting', 'सड़क प्रकाश व्यवस्था', 'पथदिवे'),
    before: CivicText(
        'A failed streetlight leaves a dark stretch.',
        'खराब स्ट्रीटलाइट से रास्ते पर अँधेरा।',
        'बंद पथदिव्यामुळे रस्त्यावर अंधार.'),
    after: CivicText(
        'Restored lighting improves visibility.',
        'प्रकाश बहाल होने से रास्ता साफ दिखता है।',
        'दिवा सुरू झाल्याने रस्ता स्पष्ट दिसतो.'),
    impact: CivicText(
        'Better visibility supports safer evening walks and more confident journeys home.',
        'बेहतर रोशनी शाम की सैर और घर लौटने का सफ़र आसान बनाती है।',
        'योग्य प्रकाशामुळे संध्याकाळी चालणे आणि घरी परतणे अधिक सोयीचे होते.'),
    report: CivicText(
        'Share the pole number, if visible, and a nearby landmark.',
        'दिखे तो खंभे का नंबर और पास की पहचान बताएँ।',
        'दिसत असल्यास खांबाचा क्रमांक व जवळची खूण द्या.'),
  ),
];

const landingWords = <String, CivicText>{
  'eyebrow': CivicText('CITIZENS MAKE THE DIFFERENCE',
      'बदलाव की शुरुआत नागरिकों से', 'बदलाची सुरुवात नागरिकांपासून'),
  'title': CivicText('A better Nanded starts with you.',
      'बेहतर नांदेड़ की शुरुआत आपसे।', 'उत्तम नांदेडची सुरुवात तुमच्यापासून.'),
  'intro': CivicText(
      'You notice the problem. Your report helps the right team find it. Together, we can make everyday places better.',
      'आप समस्या देखते हैं। आपकी शिकायत सही टीम को वहाँ पहुँचने में मदद करती है। मिलकर हम रोज़ की जगहों को बेहतर बना सकते हैं।',
      'समस्या तुम्हाला दिसते. तुमची तक्रार योग्य पथकाला ती शोधण्यास मदत करते. एकत्र येऊन आपण रोजचा परिसर अधिक चांगला करू शकतो.'),
  'examples': CivicText(
      'See what a report can set in motion',
      'देखें, एक शिकायत क्या बदल सकती है',
      'पाहा, एका तक्रारीतून काय बदलू शकते'),
  'illustration': CivicText(
      'AI-generated illustrations of possible improvements. These are not records of completed municipal work.',
      'संभावित सुधारों के एआई-निर्मित उदाहरण। ये पूरे हुए नगरपालिका कार्यों के रिकॉर्ड नहीं हैं।',
      'संभाव्य सुधारणांची एआय-निर्मित उदाहरणे. ही पूर्ण झालेल्या महानगरपालिकेच्या कामांची नोंद नाही.'),
  'before': CivicText('Before', 'पहले', 'पूर्वी'),
  'after': CivicText('After', 'बाद में', 'नंतर'),
  'drag':
      CivicText('Drag to compare', 'तुलना के लिए खिसकाएँ', 'तुलनेसाठी सरकवा'),
  'slider': CivicText('Compare the problem with the improvement',
      'समस्या और सुधार की तुलना करें', 'समस्या आणि सुधारणेची तुलना करा'),
  'reportTip': CivicText('Your report matters', 'आपकी शिकायत मायने रखती है',
      'तुमची तक्रार मोलाची आहे'),
  'demo': CivicText('Illustrative scenario', 'उदाहरण', 'प्रातिनिधिक उदाहरण'),
  'residents': CivicText('The everyday heroes are our citizens.',
      'हमारे नागरिक ही रोज़ के नायक हैं।', 'आपले नागरिकच खरे नायक.'),
  'residentsBody': CivicText(
      'A useful complaint is an act of care for your community. You do not need a title or a public profile to help improve your neighbourhood.',
      'उपयोगी शिकायत अपने समुदाय की देखभाल है। अपने पड़ोस को बेहतर बनाने के लिए पद या सार्वजनिक पहचान की ज़रूरत नहीं।',
      'योग्य तक्रार म्हणजे आपल्या समाजाची काळजी. परिसर सुधारण्यासाठी पद किंवा सार्वजनिक ओळख असणे आवश्यक नाही.'),
  'notice': CivicText('Notice & report', 'देखें और बताएँ', 'पाहा आणि कळवा'),
  'noticeBody': CivicText(
      'Share what happened and where. A clear location makes your report useful.',
      'क्या हुआ और कहाँ, बताएँ। सही जगह से आपकी शिकायत उपयोगी बनती है।',
      'काय झाले आणि कुठे, ते सांगा. नेमक्या ठिकाणामुळे तुमची तक्रार उपयोगी ठरते.'),
  'care': CivicText(
      'Help your neighbours', 'पड़ोसियों की मदद करें', 'शेजाऱ्यांना मदत करा'),
  'careBody': CivicText(
      'Report public concerns thoughtfully. Do not put yourself at risk to take a photo.',
      'सार्वजनिक समस्याएँ ज़िम्मेदारी से बताएँ। फोटो के लिए जोखिम न उठाएँ।',
      'सार्वजनिक समस्या जबाबदारीने नोंदवा. फोटोसाठी स्वतःला धोक्यात घालू नका.'),
  'verify': CivicText('Stay involved', 'जुड़े रहें', 'सहभागी राहा'),
  'verifyBody': CivicText(
      'Track progress and tell us if the issue is resolved—or still needs attention.',
      'स्थिति देखें और बताएँ कि समस्या सुलझी या अभी ध्यान चाहिए।',
      'प्रगती पाहा आणि समस्या सुटली की अजून लक्ष हवे, ते कळवा.'),
  'roleTitle': CivicText(
      'Citizen voice. Municipal action.',
      'नागरिकों की आवाज़। नगरपालिका की कार्रवाई।',
      'नागरिकांचा आवाज. महानगरपालिकेची कृती.'),
  'roleBody': CivicText(
      'Nivaran helps organise the report and its location for the responsible department. Municipal officers and field teams assess the issue and carry out the work; citizens help verify the outcome.',
      'निवारण शिकायत और स्थान को जिम्मेदार विभाग तक व्यवस्थित रूप से पहुँचाने में मदद करता है। अधिकारी और मैदानी टीम समस्या की जाँच और काम करते हैं; नागरिक परिणाम की पुष्टि करते हैं।',
      'निवारण तक्रार व ठिकाणाची माहिती जबाबदार विभागासाठी व्यवस्थित करते. अधिकारी व क्षेत्रीय पथके तपासणी करून काम करतात; नागरिक परिणामाची खात्री करून देतात.'),
  'source': CivicText(
      'Municipal imagery and emblem: Nanded City Municipal Corporation.',
      'नगरपालिका की तस्वीर और प्रतीक: नांदेड़ शहर महानगरपालिका।',
      'महानगरपालिकेचे छायाचित्र व बोधचिन्ह: नांदेड शहर महानगरपालिका.'),
  'photoCaption': CivicText('Nanded, through the municipal corporation’s lens.',
      'महानगरपालिका की नज़र से नांदेड़।', 'महानगरपालिकेच्या नजरेतून नांदेड.'),
  'finalTitle': CivicText('Be the reason your neighbourhood gets better.',
      'अपने पड़ोस के बदलाव की वजह बनें।', 'आपल्या परिसरातील बदलाचे कारण बना.'),
  'finalBody': CivicText(
      'One clear report can be the first step. Sign in or continue anonymously to get started.',
      'एक स्पष्ट शिकायत पहला कदम हो सकती है। साइन इन करें या गुमनाम रूप से शुरू करें।',
      'एक स्पष्ट तक्रार पहिले पाऊल ठरू शकते. साइन इन करा किंवा निनावी पुढे जा.'),
  'nandedTitle': CivicText(
      'Our Nanded. Our shared responsibility.',
      'हमारा नांदेड़। हमारी साझा ज़िम्मेदारी।',
      'आपले नांदेड. आपली सामायिक जबाबदारी.'),
  'nandedBody': CivicText(
      'On the banks of the Godavari in Maharashtra’s Marathwada region, Nanded brings together heritage, neighbourhood life and public spaces. Caring for the city starts with the places we use every day.',
      'महाराष्ट्र के मराठवाड़ा में गोदावरी के किनारे बसा नांदेड़ विरासत, मोहल्लों और सार्वजनिक स्थानों का शहर है। इसकी देखभाल की शुरुआत रोज़ उपयोग होने वाली जगहों से होती है।',
      'महाराष्ट्राच्या मराठवाड्यात गोदावरीच्या काठावर वसलेले नांदेड वारसा, वस्ती आणि सार्वजनिक जागांनी समृद्ध आहे. शहराची काळजी रोजच्या वापरातील जागांपासून सुरू होते.'),
  'riverTitle': CivicText(
      'Care for the Godavari', 'गोदावरी की देखभाल', 'गोदावरीची काळजी'),
  'riverBody': CivicText(
      'Report waste, overflowing drains and damaged public paths with a precise location. Cleaner surroundings help protect shared spaces.',
      'कचरा, ओसंडती नालियाँ और खराब रास्तों की सटीक जगह बताएँ। स्वच्छ परिसर साझा स्थानों की रक्षा में मदद करता है।',
      'कचरा, ओसंडणाऱ्या नाल्या आणि खराब पायवाटांचे अचूक ठिकाण कळवा. स्वच्छ परिसर सार्वजनिक जागा जपण्यास मदत करतो.'),
  'heritageTitle': CivicText('A welcoming heritage city',
      'स्वागत करता विरासत का शहर', 'वारसा जपणारे स्वागतशील शहर'),
  'heritageBody': CivicText(
      'Home to Hazur Sahib, Nanded welcomes residents and visitors alike. Safe roads, working lights and clean streets make everyday journeys better for everyone.',
      'हज़ूर साहिब का शहर नांदेड़ नागरिकों और यात्रियों का स्वागत करता है। सुरक्षित रास्ते, रोशनी और साफ सड़कें सभी का सफ़र बेहतर बनाती हैं।',
      'हजूर साहिबचे शहर नांदेड नागरिक व अभ्यागतांचे स्वागत करते. सुरक्षित रस्ते, चालू दिवे आणि स्वच्छ परिसर सर्वांचा प्रवास सुखकर करतात.'),
  'localTitle': CivicText('Every neighbourhood matters',
      'हर मोहल्ला महत्वपूर्ण है', 'प्रत्येक परिसर महत्त्वाचा'),
  'localBody': CivicText(
      'Include your ward or locality, a nearby landmark and an exact address or GPS pin. Clear details help the responsible team assess your report.',
      'वार्ड या मोहल्ला, नज़दीकी पहचान और सटीक पता या GPS पिन दें। स्पष्ट विवरण संबंधित टीम की मदद करता है।',
      'प्रभाग किंवा परिसर, जवळची खूण आणि अचूक पत्ता किंवा GPS पिन द्या. स्पष्ट तपशील संबंधित पथकाच्या तपासणीस मदत करतात.'),
  'citySource': CivicText(
      'City background: Maharashtra Tourism.',
      'शहर की जानकारी: महाराष्ट्र पर्यटन।',
      'शहराची माहिती: महाराष्ट्र पर्यटन.'),
};
