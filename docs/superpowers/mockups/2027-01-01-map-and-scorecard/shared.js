// Throwaway mockup code: sample data, a simplified map and shared behaviour for both views.
// app.html defines window.VIEWS = { map, scorecard }, each with list(items).
const RENT = [
  { id: 1, name: 'Victoria Dr at E 14th', area: 'Commercial Drive', city: 'Vancouver', price: 2650, bd: 2, ba: 1, sq: 815, at: [49.2578, -123.0655], score: 94, walk: 8, ride: 11, by: 'SkyTrain', stop: 'Commercial–Broadway', legs: [['expo', 5, 0]], balcony: 'yes', pets: 'yes', facing: 'West', kind: 'lowrise', age: 2, parts: [96, 97, 95, 100, 84], about: 'Corner suite on the second floor with a deep west-facing balcony, a gas range and a full-size washer and dryer.' },
  { id: 2, name: 'Vanness Ave at Joyce', area: 'Collingwood', city: 'Vancouver', price: 2580, bd: 2, ba: 2, sq: 790, at: [49.2402, -123.0365], score: 91, walk: 4, ride: 19, by: 'SkyTrain', stop: 'Joyce–Collingwood', legs: [['expo', 8, 0]], balcony: 'yes', pets: 'yes', facing: null, kind: 'tower', age: 1, parts: [98, 92, 95, null, 80], about: 'Split two-bedroom plan on the eleventh floor. Parking and a storage locker are included.' },
  { id: 3, name: 'E 10th at Main', area: 'Mount Pleasant', city: 'Vancouver', price: 2895, bd: 2, ba: 1, sq: 760, at: [49.2612, -123.1000], score: 89, walk: 15, ride: 6, by: 'SkyTrain', stop: 'Main Street–Science World', legs: [['expo', 4, 0]], balcony: 'yes', pets: 'yes', facing: 'East', kind: 'living', age: 5, parts: [82, 95, 95, 40, 92], about: 'Top-floor character suite with original fir floors, a small balcony and morning light.' },
  { id: 4, name: 'Dawson St at Willingdon', area: 'Brentwood', city: 'Burnaby', price: 2790, bd: 2, ba: 2, sq: 842, at: [49.2650, -123.0030], score: 87, walk: 4, ride: 27, by: 'SkyTrain', stop: 'Brentwood Town Centre', legs: [['mill', 5, 1], ['expo', 5, 0]], balcony: 'yes', pets: null, facing: 'West', kind: 'tower', age: 3, parts: [88, 78, 85, 100, 86], about: 'Newer concrete building with a gym and a wide balcony looking toward the city.' },
  { id: 5, name: 'Beresford St at Willingdon', area: 'Metrotown', city: 'Burnaby', price: 2500, bd: 2, ba: 1, sq: 805, at: [49.2262, -123.0060], score: 84, walk: 5, ride: 23, by: 'SkyTrain', stop: 'Metrotown', legs: [['expo', 10, 0]], balcony: 'yes', pets: 'yes', facing: 'South', kind: 'lowrise', age: 6, parts: [100, 82, 95, 55, 70], about: 'Bright south-side suite across from the park, with heat and hot water included.' },
  { id: 6, name: 'W 4th at Balsam', area: 'Kitsilano', city: 'Vancouver', price: 2880, bd: 2, ba: 1, sq: 720, at: [49.2680, -123.1610], score: 79, walk: 3, ride: 26, by: 'Bus', stop: 'W 4th at Balsam', path: [[49.2680, -123.1610], [49.2680, -123.1400], [49.2745, -123.1330], [49.2834, -123.1163], [49.2856, -123.1117]], balcony: 'no', pets: 'yes', facing: 'West', kind: 'house', age: 4, parts: [84, 80, 60, 100, 82], about: 'Main floor of a house, six blocks from the beach, with a shared back garden.' },
  { id: 7, name: 'Laneway off E Pender', area: 'Hastings–Sunrise', city: 'Vancouver', price: 2400, bd: 2, ba: 1, sq: 680, at: [49.2797, -123.0450], score: 76, walk: 3, ride: 25, by: 'Bus', stop: 'Hastings at Renfrew', path: [[49.2797, -123.0450], [49.2812, -123.0450], [49.2812, -123.1000], [49.2845, -123.1110], [49.2856, -123.1117]], balcony: 'no', pets: 'yes', facing: null, kind: 'house', age: 8, parts: [100, 81, 60, null, 66], about: 'Detached laneway house with its own entrance and a small fenced patio.' },
  { id: 8, name: 'Cambie St at W 39th', area: 'Oakridge', city: 'Vancouver', price: 2850, bd: 2, ba: 2, sq: 870, at: [49.2352, -123.1185], score: 74, walk: 5, ride: 15, by: 'SkyTrain', stop: 'Oakridge–41st Avenue', legs: [['can', 6, 0]], balcony: 'yes', pets: 'no', facing: 'West', kind: 'living', age: 2, parts: [86, 93, 45, 100, 78], about: 'Quiet garden-side suite with air conditioning and a large covered balcony. The building does not allow pets.' },
  { id: 9, name: 'Royal Oak Ave at Imperial', area: 'Royal Oak', city: 'Burnaby', price: 2350, bd: 2, ba: 1, sq: 830, at: [49.2185, -122.9905], score: 68, walk: 7, ride: 27, by: 'SkyTrain', stop: 'Royal Oak', legs: [['expo', 11, 0]], balcony: 'yes', pets: null, facing: 'East', kind: 'lowrise', age: 12, parts: [100, 68, 80, 40, 52], about: 'Older, well-kept building with large rooms and shared laundry on each floor.' }
];
const sale = (base, o) => Object.assign({}, RENT.find(h => h.id === base), o);
const SALE = [
  sale(1, { id: 1, name: 'Woodland Dr at E 8th', price: 879000, sq: 842, score: 93, at: [49.2630, -123.0715], ride: 11, walk: 9, age: 3, parts: [92, 96, 95, 100, 84], about: 'Corner two-bedroom in a small, self-managed building, with a west-facing balcony and a new roof.' }),
  sale(5, { id: 2, name: 'Sussex Ave at Kingsway', price: 815000, sq: 880, score: 90, at: [49.2290, -123.0010], facing: 'West', age: 5, parts: [98, 82, 95, 100, 76], about: 'Renovated suite with a wide balcony, one parking stall and a storage locker.' }),
  sale(4, { id: 3, name: 'Lougheed Hwy at Madison', price: 799000, sq: 820, score: 86, at: [49.2668, -123.0090], pets: 'yes', age: 1, parts: [96, 78, 95, 100, 72], about: 'High-floor home in a newer concrete tower, with views toward the city.' }),
  sale(3, { id: 4, name: 'Quebec St at E 12th', price: 949000, sq: 795, score: 84, at: [49.2590, -123.1025], age: 9, parts: [74, 95, 95, 40, 90], about: 'Top-floor suite with original floors, tall windows and a small balcony.' }),
  sale(8, { id: 5, name: 'Ash St at W 41st', price: 989000, sq: 905, score: 77, at: [49.2335, -123.1200], age: 6, parts: [70, 93, 60, 100, 78], pets: null, about: 'Garden-level home with air conditioning and a covered balcony.' }),
  sale(7, { id: 6, name: 'Triumph St at Nanaimo', price: 725000, sq: 690, score: 73, at: [49.2850, -123.0530], stop: 'Hastings at Nanaimo', age: 14, kind: 'lowrise', parts: [100, 81, 60, null, 64], about: 'Compact two-bedroom close to the port, sold with one parking stall.' }),
  sale(9, { id: 7, name: 'Imperial St at MacPherson', price: 689000, sq: 865, score: 69, at: [49.2220, -122.9950], age: 21, parts: [100, 68, 80, 40, 52], about: 'Well-kept older suite with large rooms and a shared garden.' })
];
const PARTS = ['Price and size', 'Commute', 'Must-haves', 'Direction', 'Wishes'];
const LINES = {
  expo: [[49.2856, -123.1117], [49.2857, -123.1202], [49.2834, -123.1163], [49.2795, -123.1096], [49.2731, -123.1005], [49.2625, -123.0692], [49.2483, -123.0559], [49.2443, -123.0459], [49.2384, -123.0318], [49.2297, -123.0127], [49.2258, -123.0037], [49.2200, -122.9884], [49.2123, -122.9592], [49.2010, -122.9127]],
  mill: [[49.2658, -123.0790], [49.2625, -123.0692], [49.2589, -123.0453], [49.2608, -123.0328], [49.2649, -123.0135], [49.2664, -123.0016], [49.2647, -122.9822], [49.2592, -122.9640], [49.2546, -122.9390], [49.2480, -122.8970]],
  can: [[49.2856, -123.1117], [49.2825, -123.1187], [49.2746, -123.1219], [49.2665, -123.1158], [49.2629, -123.1145], [49.2492, -123.1158], [49.2330, -123.1166], [49.2264, -123.1161], [49.2095, -123.1170], [49.1970, -123.1260]]
};
const LAND = [
  [[49.255, -123.262], [49.272, -123.262], [49.279, -123.24], [49.2765, -123.213], [49.2725, -123.195], [49.273, -123.175], [49.2735, -123.156], [49.2775, -123.150], [49.278, -123.143], [49.2745, -123.137], [49.2715, -123.131], [49.268, -123.118], [49.2695, -123.110], [49.2735, -123.1035], [49.2755, -123.107], [49.273, -123.115], [49.2725, -123.122], [49.2755, -123.131], [49.2785, -123.138], [49.2865, -123.144], [49.293, -123.152], [49.302, -123.158], [49.309, -123.157], [49.3135, -123.142], [49.309, -123.127], [49.3008, -123.117], [49.2965, -123.126], [49.294, -123.133], [49.2915, -123.125], [49.2888, -123.111], [49.2860, -123.100], [49.287, -123.08], [49.289, -123.06], [49.2945, -123.026], [49.293, -123.0], [49.2915, -122.985], [49.2945, -122.96], [49.289, -122.92], [49.283, -122.88], [49.28, -122.5], [49.17, -122.5], [49.192, -122.93], [49.1985, -123.0], [49.2065, -123.03], [49.2055, -123.08], [49.2015, -123.13], [49.2075, -123.16], [49.2165, -123.205], [49.235, -123.225]],
  [[49.36, -123.6], [49.34, -123.25], [49.3275, -123.16], [49.3215, -123.138], [49.3165, -123.11], [49.3095, -123.083], [49.3055, -123.06], [49.3005, -123.026], [49.304, -122.985], [49.3065, -122.95], [49.3, -122.9], [49.32, -122.5], [49.9, -122.5], [49.9, -123.6]],
  [[49.2105, -123.205], [49.2025, -123.16], [49.197, -123.13], [49.2005, -123.08], [49.2015, -123.03], [49.193, -122.99], [49.18, -122.93], [49.14, -122.5], [48.8, -122.5], [48.8, -123.205]]
];
const PARKS = [
  [[49.2945, -123.1335], [49.296, -123.147], [49.302, -123.157], [49.309, -123.156], [49.313, -123.142], [49.3085, -123.127], [49.3008, -123.118], [49.2975, -123.127]],
  [[49.2440, -123.1165], [49.2440, -123.1090], [49.2395, -123.1090], [49.2395, -123.1165]],
  [[49.2315, -123.0230], [49.2310, -123.0125], [49.2245, -123.0125], [49.2240, -123.0230]],
  [[49.2580, -123.0660], [49.2580, -123.0610], [49.2535, -123.0610], [49.2535, -123.0660]],
  [[49.2440, -122.9820], [49.2440, -122.9620], [49.2330, -122.9620], [49.2330, -122.9820]],
  [[49.279, -123.240], [49.268, -123.200], [49.235, -123.196], [49.232, -123.215], [49.245, -123.235]]
];
const ROADS = [
  [[49.2640, -123.210], [49.2635, -123.14], [49.2625, -123.07], [49.2590, -123.045], [49.2665, -123.0], [49.2600, -122.96], [49.2500, -122.90]],
  [[49.2845, -123.111], [49.2812, -123.10], [49.2812, -122.96], [49.2780, -122.90]],
  [[49.2645, -123.1005], [49.2487, -123.0655], [49.2375, -123.040], [49.2305, -123.010], [49.2205, -122.975], [49.2080, -122.93]],
  [[49.2834, -123.117], [49.2745, -123.133], [49.2635, -123.1385], [49.2050, -123.1400]],
  [[49.2850, -123.0995], [49.2100, -123.1010]], [[49.2590, -123.0770], [49.2050, -123.0775]],
  [[49.2730, -123.1150], [49.2095, -123.1165]], [[49.2335, -123.215], [49.2335, -123.100], [49.2325, -123.030]],
  [[49.2490, -123.185], [49.2490, -123.066]], [[49.2155, -123.200], [49.2090, -123.14], [49.2110, -123.05], [49.2060, -122.99]],
  [[49.2920, -123.0235], [49.2070, -123.0235]], [[49.2860, -123.003], [49.2240, -123.003]],
  [[49.2850, -123.0565], [49.2420, -123.0560]], [[49.2850, -123.0695], [49.2490, -123.0670]],
  [[49.2680, -123.205], [49.2680, -123.140]],
  [[49.330, -123.040], [49.2945, -123.026], [49.281, -123.028], [49.262, -123.025], [49.2565, -123.010], [49.250, -122.99], [49.243, -122.94], [49.24, -122.88]]
];
const PLACES = [['Burnaby', 49.2510, -122.9870], ['English Bay', 49.2860, -123.1760], ['Burrard Inlet', 49.2985, -123.0700], ['North Vancouver', 49.3180, -123.0720], ['Stanley Park', 49.3045, -123.1390]];

// Everything that changes between renting and buying.
const DEALS = {
  rent: { homes: RENT, max: 2900, steps: [2400, 2500, 2700, 2900], label: 'Rent', upto: 'Rent up to', low: 'Lowest rent', per: ' a month', cut: 2700, cheap: 'Keep rent under $2,700',
    msgs: ['Two bedrooms to rent under $2,900, with a balcony if possible. I have a cat and work near Waterfront Station.', 'I searched Vancouver and Burnaby and ranked 9 homes. Victoria Dr at E 14th fits best: it has a west-facing balcony, allows pets and is 19 minutes from work.', 'One home does not allow pets, and two listings do not say. Want to narrow it down?'] },
  buy: { homes: SALE, max: 1000000, steps: [700000, 800000, 900000, 1000000], label: 'Price', upto: 'Price up to', low: 'Lowest price', per: '', cut: 800000, cheap: 'Keep the price under $800,000',
    msgs: ['Two bedrooms to buy under $1,000,000, with a balcony if possible. I have a cat and work near Waterfront Station.', 'I searched Vancouver and Burnaby and ranked 7 homes for sale. Woodland Dr at E 8th fits best: it has a west-facing balcony, allows pets and is 20 minutes from work.', 'Two listings do not say whether pets are allowed. Want to narrow it down?'] }
};
const talk = d => DEALS[d].msgs.map((text, i) => ({ who: i ? 'app' : 'you', text }));
const D = () => DEALS[S.deal], homes = () => D().homes;
const S = { deal: 'rent', design: 'map', max: 2900, commute: 40, city: 'both', beds: 2, pets: false, balcony: false, sort: 'match', pin: 'rank', open: null, feat: 1, chat: false, filters: false, saved: false, toast: '',
  msgs: talk('rent') };
const $ = (q, r = document) => r.querySelector(q);
const money = n => '$' + n.toLocaleString('en-CA');
const short = n => n >= 1e6 ? '$' + +(n / 1e6).toFixed(2) + 'M' : n >= 1e5 ? '$' + Math.round(n / 1e3) + 'K' : money(n);
const pinText = h => S.pin === 'rank' ? h.id : S.pin === 'match' ? h.score + '%' : short(h.price);
const onMap = () => S.design === 'map';
const total = h => h.walk + h.ride;
const phone = () => innerWidth < 760;
const word = v => v === 'yes' ? 'Yes' : v === 'no' ? 'No' : 'Not stated';

function results() {
  const key = { match: h => -h.score, price: h => h.price, commute: total }[S.sort];
  return homes().filter(h => h.price <= S.max && total(h) <= S.commute && h.bd >= S.beds && (S.city === 'both' || h.city === S.city) && (!S.pets || h.pets === 'yes') && (!S.balcony || h.balcony === 'yes')).sort((a, b) => key(a) - key(b));
}
function criteria(h) {
  return [
    ['Under ' + money(S.max), h.price <= S.max ? 'yes' : 'no', money(h.price)],
    [S.beds + ' or more bedrooms', h.bd >= S.beds ? 'yes' : 'no', h.bd + ' bedrooms'],
    ['Work within ' + S.commute + ' minutes', total(h) <= S.commute ? 'yes' : 'no', total(h) + ' minutes'],
    ['Balcony', h.balcony, h.balcony === 'yes' ? 'Yes' : 'None'],
    ['Allows pets', h.pets, word(h.pets)],
    ['Faces west', h.facing === 'West' ? 'yes' : h.facing ? 'no' : null, h.facing || 'Not stated']
  ];
}
const ICON = { yes: '<path d="M3 8.5l3.2 3.2L13 5"/>', no: '<path d="M4 4l8 8M12 4l-8 8"/>', null: '<path d="M4 8h8"/>' };
const mark = v => `<svg class="mark ${v || 'unk'}" viewBox="0 0 16 16" role="img" aria-label="${word(v)}">${ICON[v]}</svg>`;

let artN = 0;
// Illustrated stand-ins for listing photos.
function art(h, kind = h.kind) {
  const sky = [['#9cc9e8', '#f6dcc2'], ['#7fb4dc', '#dcecf3'], ['#f2b48c', '#fbe3c0'], ['#88a9d6', '#f3cfd0'], ['#a9d3e4', '#f4efd9']][h.id % 5];
  const wall = ['#c9693f', '#e8ddcb', '#4f6f86', '#d9a441', '#8a4b52'][h.id % 5], g = 'g' + (++artN);
  let b = '';
  const hills = '<path d="M0 158L52 112l34 24 48-50 44 42 38-24 60 48 50-34 74 52v60H0z" fill="#6f8fae" opacity=".55"/><path d="M0 182q90-34 190-14t210-10v60H0z" fill="#4f7a6b" opacity=".75"/>';
  const tree = (x, y, s) => `<path d="M${x} ${y}l${-16 * s} ${-26 * s}h${8 * s}l${-11 * s} ${-22 * s}h${8 * s}l${11 * s} ${-26 * s} ${11 * s} ${26 * s}h${8 * s}l${-11 * s} ${22 * s}h${8 * s}z" fill="#27584b"/><path d="M${x} ${y}V${y - 74 * s}l${11 * s} ${26 * s}h${8 * s}l${-11 * s} ${22 * s}h${8 * s}z" transform="translate(${-19 * s + 19 * s} 0)" fill="#1d463d" opacity=".55"/>`;
  if (kind === 'tower') {
    for (let r = 0; r < 11; r++) for (let c = 0; c < 4; c++) b += `<rect x="${152 + c * 25}" y="${32 + r * 19}" width="20" height="12" fill="${(r * 3 + c + h.id) % 5 ? '#dff0f7' : '#ffd98a'}"/>` + (c % 3 ? '' : `<rect x="${149 + c * 25}" y="${42 + r * 19}" width="26" height="4" fill="#fff"/>`);
    b = hills + '<rect x="36" y="118" width="62" height="142" fill="#a9b9c6"/><rect x="304" y="92" width="58" height="168" fill="#93a8ba"/>' + `<rect x="144" y="20" width="112" height="240" fill="${wall}"/><path d="M256 20l22 10v230h-22z" fill="#17293a" opacity=".45"/>` + b + '<rect y="238" width="400" height="22" fill="#3b4b52"/>' + tree(112, 244, .8) + tree(300, 246, 1);
  } else if (kind === 'lowrise') {
    for (let r = 0; r < 3; r++) for (let c = 0; c < 4; c++) b += `<rect x="${78 + c * 64}" y="${76 + r * 54}" width="38" height="34" fill="${(r + c + h.id) % 4 ? '#d4e8f0' : '#ffdb94'}"/><path d="M${97 + c * 64} ${76 + r * 54}v34" stroke="#fff" stroke-width="3"/>` + (c % 2 ? `<path d="M${70 + c * 64} ${112 + r * 54}h54M${70 + c * 64} ${98 + r * 54}h54" stroke="#263844" stroke-width="3"/>` : '');
    b = hills + `<rect x="58" y="58" width="276" height="190" fill="${wall}"/><path d="M50 50h292v12H50z" fill="#263844"/><path d="M334 62l20 8v178h-20z" fill="#17293a" opacity=".4"/>` + b + '<path d="M0 240h400v20H0z" fill="#7b9a63"/>' + tree(40, 250, 1.35) + tree(366, 252, 1.1);
  } else if (kind === 'house') {
    b = hills + `<path d="M92 128h216v116H92z" fill="${wall}"/><path d="M76 132L200 48l124 84z" fill="#33444f"/><path d="M200 48l124 84H226z" fill="#1f2e38"/><rect x="118" y="152" width="62" height="46" fill="#ffe0a0"/><path d="M149 152v46M118 175h62" stroke="#fff" stroke-width="4"/><rect x="224" y="158" width="38" height="86" fill="#f4f0e6"/><rect x="231" y="166" width="24" height="30" fill="#c9e2ec"/><path d="M180 96h40v26h-40z" fill="#ffe0a0"/><path d="M212 244h62v10h-62z" fill="#cfc8ba"/><path d="M0 244h400v16H0z" fill="#7b9a63"/><path d="M104 244q8-24 26-14 10-16 26 0 16-8 20 14z" fill="#3f6d4d"/>` + tree(44, 250, 1.5) + tree(352, 252, 1.25);
  } else {
    b = `<rect width="400" height="260" fill="#efe6d8"/><svg x="96" y="26" width="208" height="130" viewBox="40 30 320 200" preserveAspectRatio="xMidYMid slice"><rect width="400" height="260" fill="url(#${g})"/>${hills}</svg><path d="M96 26h208v130H96zM165 26v130M235 26v130" fill="none" stroke="#fff" stroke-width="7"/><path d="M0 190h400v70H0z" fill="#b98352"/><path d="M110 190h190l54 70H66z" fill="#ffe3ae" opacity=".55"/><path d="M0 0h66v190H0z" fill="${wall}" opacity=".35"/><path d="M128 158q0-12 14-12h118q14 0 14 12v18H128z" fill="${wall}"/><path d="M112 168q0-9 10-9t10 9v12h138v-12q0-9 10-9t10 9v36H112z" fill="${wall}"/><path d="M112 190h178v14H112z" fill="#17293a" opacity=".25"/><rect x="340" y="92" width="4" height="118" fill="#3a3330"/><path d="M322 92l8-30h24l8 30z" fill="#ffd27a"/><path d="M40 214q-22-36-8-62 12 18 12 42 2-34 24-44 4 30-18 64z" fill="#3f6d4d"/><path d="M28 212h34l-5 28H33z" fill="#f7f3ea"/>`;
  }
  return `<svg class="art" viewBox="0 0 400 260" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><defs><linearGradient id="${g}" x2="0" y2="1"><stop stop-color="${sky[0]}"/><stop offset="1" stop-color="${sky[1]}"/></linearGradient></defs><rect width="400" height="260" fill="url(#${g})"/>${b}</svg>`;
}

function drawMap() {
  const box = $('#map .canvas'); if (!box) return;
  const w = box.clientWidth, h = box.clientHeight; if (!w || !h) return;
  const c = Math.cos(49.25 * Math.PI / 180), pts = homes().map(x => x.at).concat([[49.2875, -123.1117]]);
  const X = pts.map(p => p[1] * c), Y = pts.map(p => -p[0]), x0 = Math.min(...X), x1 = Math.max(...X), y0 = Math.min(...Y), y1 = Math.max(...Y);
  const cap = onMap() && !phone() && !S.open ? 400 : 0, k = Math.min((w - cap - 110) / (x1 - x0), (h - 130) / (y1 - y0));
  const P = p => [(p[1] * c - (x0 + x1) / 2) * k + (w + cap) / 2, (-p[0] - (y0 + y1) / 2) * k + h / 2];
  const L = a => 'M' + a.map(p => P(p).map(n => n.toFixed(1)).join(' ')).join('L');
  const shown = results(), cur = homes().find(x => x.id === (S.hot || S.open || (onMap() ? S.feat : null))), open = homes().find(x => x.id === S.open);
  let route = '';
  if (open) {
    const path = open.path && [open.at, ...open.path.slice(1)] || [open.at].concat(...open.legs.map(([l, a, b]) => LINES[l].slice(b, a + 1).reverse()));
    route = `<path class="route-bg" d="${L(path)}"/><path class="route" d="${L(path)}"/>`;
  }
  const work = P(LINES.expo[0]);
  box.innerHTML = `<svg width="${w}" height="${h}" aria-hidden="true"><rect class="sea" width="100%" height="100%"/>${LAND.map(a => `<path class="land" d="${L(a)}Z"/>`).join('')}${PARKS.map(a => `<path class="park" d="${L(a)}Z"/>`).join('')}${ROADS.map(a => `<path class="road" d="${L(a)}"/>`).join('')}${Object.keys(LINES).map(l => `<path class="rail ${l}" d="${L(LINES[l])}"/>`).join('')}${Object.values(LINES).flat().map(p => { const q = P(p); return `<circle class="stop" cx="${q[0]}" cy="${q[1]}" r="2.6"/>`; }).join('')}${PLACES.map(([t, a, b]) => { const q = P([a, b]); return q[0] < 50 || q[0] > w - 50 ? '' : `<text class="place" x="${q[0]}" y="${q[1]}" text-anchor="middle">${t}</text>`; }).join('')}${route}</svg><span class="work" style="left:${work[0]}px;top:${work[1]}px">Work</span>` +
    shown.slice().reverse().map(x => { const q = P(x.at); return `<button class="pin ${cur === x ? 'hot' : ''}" data-act="pick" data-id="${x.id}" style="left:${q[0]}px;top:${q[1]}px" aria-label="Number ${x.id}, ${x.name}, ${money(x.price)}, ${x.score}% match">${pinText(x)}</button>`; }).join('');
}

const opt = (v, cur, t) => `<option value="${v}" ${String(v) === String(cur) ? 'selected' : ''}>${t}</option>`;
function filters() {
  return `<button class="sum" data-act="filters" aria-expanded="${S.filters}"><b>${S.city === 'both' ? 'Vancouver, Burnaby' : S.city}</b><span>${D().upto} ${short(S.max)}, ${S.beds}+ beds</span></button>
  <div class="fields ${S.filters ? 'show' : ''}">
  <div class="two deal" role="group" aria-label="Rent or buy"><button data-act="deal" data-id="rent" aria-pressed="${S.deal === 'rent'}">Rent</button><button data-act="deal" data-id="buy" aria-pressed="${S.deal === 'buy'}">Buy</button></div>
  <select id="f-city" aria-label="Where">${opt('both', S.city, 'Vancouver, Burnaby')}${opt('Vancouver', S.city, 'Vancouver')}${opt('Burnaby', S.city, 'Burnaby')}</select>
  <select id="f-max" aria-label="${D().upto}">${[...new Set([...D().steps, S.max])].sort((a, b) => a - b).map(v => opt(v, S.max, D().upto + ' ' + money(v))).join('')}</select>
  <select id="f-beds" aria-label="Bedrooms">${opt(2, S.beds, '2 or more bedrooms')}${opt(3, S.beds, '3 or more bedrooms')}</select>
  <select id="f-commute" aria-label="Time to work">${[20, 25, 30, 40].map(v => opt(v, S.commute, v + ' min or less to work')).join('')}</select>
  <button class="tog" data-act="pets" aria-pressed="${S.pets}">Pets</button><button class="tog" data-act="balcony" aria-pressed="${S.balcony}">Balcony</button></div>`;
}
function bar(n) {
  return `<div class="bar"><h1>${n} ${n === 1 ? 'home' : 'homes'}${S.deal === 'buy' ? ' for sale' : ' for rent'}</h1><label class="sort">Sort by<select id="f-sort">${opt('match', S.sort, 'Best match')}${opt('price', S.sort, D().low)}${opt('commute', S.sort, 'Shortest trip')}</select></label></div>`;
}
const none = () => `<div class="none"><h2>No homes fit all of this</h2><p>Nothing matches these limits in the current results. Loosen one, or start over from your saved preferences.</p><button class="main" data-act="reset">Reset filters</button></div>`;

function detail(h) {
  const c = criteria(h), met = c.filter(x => x[1] === 'yes').length;
  return `<div class="d-pic">${art(h)}${h.kind === 'living' ? '' : art(h, 'living')}<button class="x" data-act="close" aria-label="Close details">${'<svg viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8"/></svg>'}</button></div>
  <div class="d-body"><p class="d-price">${money(h.price)} <span>${D().per}</span></p><h2 tabindex="-1">${h.name}</h2><p class="muted">${h.area}, ${h.city}. ${h.bd} bedrooms, ${h.ba} bath, ${h.sq} sq ft. Listed ${h.age} ${h.age === 1 ? 'day' : 'days'} ago.</p>
  <section><h3>Ranked ${h.id} with a ${h.score}% match</h3>${PARTS.map((p, i) => `<div class="part"><span>${p}</span><i><b style="width:${h.parts[i] || 0}%"></b></i><em>${h.parts[i] == null ? 'Not stated' : h.parts[i] + '%'}</em></div>`).join('')}</section>
  <section><h3>Meets ${met} of ${c.length} things you asked for</h3><ul class="crit">${c.map(x => `<li>${mark(x[1])}<span>${x[0]}</span><em>${x[2]}</em></li>`).join('')}</ul></section>
  <section><h3>${total(h)} minutes to work</h3><p>${h.walk} minute walk to ${h.stop}, then ${h.ride} minutes by ${h.by === 'Bus' ? 'bus' : 'SkyTrain'} to Waterfront.</p></section>
  <section><h3>Summary written by AI</h3><p>${h.score > 85 ? 'A strong fit for your budget and commute.' : 'A partial fit that trades one of your must-haves for price or space.'} ${h.pets === null ? 'The listing does not mention pets, so ask before you visit.' : h.pets === 'no' ? 'Pets are not allowed, which rules it out for your cat.' : 'Pets are allowed.'}</p><h3>From the listing</h3><p>${h.about}</p><p class="muted">Listed by Sample Brokerage</p></section>
  <button class="main" data-act="orig">View original listing</button></div>`;
}
const ASKS = () => [['pets', 'Only homes that allow pets'], ['cheap', D().cheap], ['fast', 'Work within 25 minutes']];
function chat() {
  return `<div class="c-head"><h2>Assistant</h2><button class="x" data-act="chat" aria-label="Close assistant"><svg viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8"/></svg></button></div>
  <div class="c-log" role="log">${S.msgs.map((m, i) => `<div class="msg ${m.who}"></div>`).join('')}</div>
  <div class="c-ask">${ASKS().map(a => `<button data-act="ask" data-id="${a[0]}">${a[1]}</button>`).join('')}</div>
  <form class="c-form"><label class="vh" for="c-in">Message</label><input id="c-in" autocomplete="off" placeholder="Ask for a change"><button class="main">Send</button></form>`;
}
function fillChat() {
  document.querySelectorAll('#chat .msg').forEach((el, i) => {
    const m = S.msgs[i]; el.textContent = m.text;
    if (m.change) { const d = document.createElement('div'); d.className = 'change'; d.textContent = 'Filter changed: ' + m.change; const u = document.createElement('button'); u.textContent = 'Undo'; u.dataset.act = 'undo'; u.dataset.id = i; if (!m.undone) d.append(u); else d.append(' (undone)'); el.append(d); }
  });
  const log = $('#chat .c-log'); if (log) log.scrollTop = log.scrollHeight;
}
function ask(id, text) {
  const before = { pets: S.pets, max: S.max, commute: S.commute };
  S.msgs.push({ who: 'you', text: text || ASKS().find(a => a[0] === id)[1] });
  const change = { pets: 'allows pets', cheap: D().upto.toLowerCase() + ' ' + money(D().cut), fast: '25 minutes or less to work' }[id];
  if (id === 'pets') S.pets = true; if (id === 'cheap') S.max = D().cut; if (id === 'fast') S.commute = 25;
  const n = results().length, top = results()[0];
  S.msgs.push(change ? { who: 'app', text: `${n} ${n === 1 ? 'home fits' : 'homes fit'}.` + (top ? ` ${top.name} is the best match at ${money(top.price)}.` : ' You could loosen the price or the commute.'), change, before } : { who: 'app', text: 'This mockup only answers the three suggestions below. The real assistant will take any request.' });
  render();
}

function render() {
  const items = results();
  if (onMap() && items.length && !items.find(h => h.id === S.feat)) S.feat = items[0].id;
  document.body.dataset.design = S.design; document.body.classList.toggle('chatting', S.chat); document.body.classList.toggle('detailing', !!S.open);
  $('#filters').innerHTML = filters();
  const sc = $('#results').scrollTop, sx = ($('.strip') || {}).scrollLeft || 0;
  $('#results').innerHTML = bar(items.length) + (items.length ? VIEWS[S.design].list(items) : none()); $('#results').scrollTop = sc; const st = $('.strip'); if (st) { st.scrollLeft = sx; const on = $('[aria-pressed=true]', st); if (on) { const a = on.offsetLeft - st.offsetLeft; if (a < sx || a + on.offsetWidth > sx + st.clientWidth) st.scrollLeft = a - 16; } }
  $('#save').textContent = S.saved ? 'Saved' : 'Save search'; $('#save').setAttribute('aria-pressed', S.saved);
  ['rank', 'price', 'match'].forEach(p => $('#pin-' + p).setAttribute('aria-pressed', S.pin === p)); $('#pin-price').textContent = D().label;
  document.querySelectorAll('#design button').forEach(b => b.setAttribute('aria-pressed', b.dataset.id === S.design));
  const fh = homes().find(x => x.id === S.feat); $('#cap').hidden = !onMap() || !items.length || !!S.open; $('#cap').innerHTML = fh ? VIEWS.map.card(fh) : '';
  $('#chat').innerHTML = S.chat ? chat() : ''; $('#chat').hidden = !S.chat; if (S.chat) fillChat();
  const h = homes().find(x => x.id === S.open); $('#detail').hidden = !h; $('#detail').innerHTML = h ? detail(h) : '';
  document.querySelectorAll('#nav button').forEach(b => b.setAttribute('aria-current', S.chat ? b.dataset.id === 'chat' : b.dataset.id === S.design));
  drawMap();
}
let tt; function toast(t) { const e = $('#toast'); e.textContent = t; e.classList.add('show'); clearTimeout(tt); tt = setTimeout(() => e.classList.remove('show'), 2600); }

function start() {
  try { if (VIEWS[localStorage.getItem('design')]) S.design = localStorage.getItem('design'); } catch (e) {}
  document.body.insertAdjacentHTML('afterbegin', `<header id="top"><strong class="logo">Home search</strong><div class="two" id="design" role="group" aria-label="View"><button data-act="design" data-id="map">Map</button><button data-act="design" data-id="scorecard">Scorecard</button></div><div class="acts"><button id="save" data-act="save"></button><button class="main" data-act="chat">Assistant</button></div><div id="filters"></div></header>
  <main id="work"><section id="results" aria-label="Homes" tabindex="-1"></section><section id="map" aria-label="Map"><div class="canvas"></div><div id="cap"></div><div class="seg" role="group" aria-label="Pin labels"><button id="pin-rank" data-act="pin" data-id="rank">Rank</button><button id="pin-price" data-act="pin" data-id="price">Rent</button><button id="pin-match" data-act="pin" data-id="match">Match score</button></div><p class="note">Simplified map</p></section><aside id="chat" aria-label="Assistant" hidden></aside><aside id="detail" aria-label="Listing details" hidden></aside></main>
  <nav id="nav" aria-label="Views"><button data-act="design" data-id="map">Map</button><button data-act="design" data-id="scorecard">Scorecard</button><button data-act="chat" data-id="chat">Assistant</button></nav><div id="toast" role="status"></div>`);
  addEventListener('click', e => {
    const b = e.target.closest('[data-act]'); if (!b) return; const a = b.dataset.act, id = b.dataset.id;
    if (a === 'open') { S.open = +id; S.chat = S.chat && !phone(); }
    else if (a === 'pick') { if (onMap()) { S.feat = +id; if (S.open) S.open = +id; } else S.open = +id; }
    else if (a === 'feat') { if (phone()) S.open = +id; else if (S.open) S.open = +id; S.feat = +id; }
    else if (a === 'deal') { if (S.deal === id) return; Object.assign(S, { deal: id, max: DEALS[id].max, open: null, feat: 1, msgs: talk(id) }); }
    else if (a === 'close') S.open = null;
    else if (a === 'chat') { S.chat = !S.chat; if (S.chat) S.open = null; }
    else if (a === 'design') { if (S.open) S.feat = S.open; if (phone()) { S.chat = false; S.open = null; } S.design = id; try { localStorage.setItem('design', id); } catch (e) {} }
    else if (a === 'pin') S.pin = id;
    else if (a === 'pets' || a === 'balcony') S[a] = !S[a];
    else if (a === 'filters') S.filters = !S.filters;
    else if (a === 'save') { S.saved = !S.saved; toast(S.saved ? 'Search saved' : 'Search removed from saved'); }
    else if (a === 'reset') Object.assign(S, { max: D().max, commute: 40, city: 'both', beds: 2, pets: false, balcony: false });
    else if (a === 'orig') return toast('In the real app this opens the source listing');
    else if (a === 'ask') return ask(id);
    else if (a === 'undo') { const m = S.msgs[+id]; Object.assign(S, m.before); m.undone = true; }
    render();
    if (a === 'open' || a === 'pick') { const t = $('#detail h2'); if (t) t.focus({ preventScroll: true }); }
    if (a === 'feat' || a === 'pin' || a === 'deal' || a === 'design' || a === 'pets' || a === 'balcony' || a === 'filters') { const t = $(`[data-act="${a}"]` + (id ? `[data-id="${id}"]` : '')); if (t) t.focus({ preventScroll: true }); }
  });
  addEventListener('change', e => { const k = { 'f-city': 'city', 'f-max': 'max', 'f-beds': 'beds', 'f-commute': 'commute', 'f-sort': 'sort' }[e.target.id]; if (!k) return; const v = e.target.value; S[k] = isNaN(v) ? v : +v; render(); $('#' + e.target.id).focus(); });
  addEventListener('submit', e => { e.preventDefault(); const t = $('#c-in').value.trim(); if (!t) return; ask(/pet|cat|dog/i.test(t) ? 'pets' : /2,?700|800|cheap/i.test(t) ? 'cheap' : /25|commute|minute/i.test(t) ? 'fast' : 'other', t); $('#c-in').focus(); });
  addEventListener('keydown', e => { if (e.key === 'Escape') { S.open = null; S.chat = false; render(); } });
  const hot = e => { const r = e.target.closest && e.target.closest('#results [data-home]'); const id = r ? +r.dataset.home : null; if (id === (S.hot || null)) return; S.hot = id; drawMap(); };
  addEventListener('mouseover', hot); addEventListener('focusin', hot);
  const ro = new ResizeObserver(drawMap); ro.observe($('#map .canvas'));
  render();
}
