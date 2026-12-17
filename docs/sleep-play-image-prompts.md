# 睡姿与捣乱动作原画

使用内置 ImageGen 的参考图编辑模式，输出透明背景 PNG。参考图和最终文件位于 [deskpaw/assets](../deskpaw/assets/)。第二次编辑使用该动作的初稿，修正叼饼干和拉线时的眼睛与嘴巴时还参考了原始 corgi.png。下方只链接程序采用的最终素材。

颠球和跑圈使用已有抬爪和跑步素材。小球由 Qt 绘制，动作时间和过渡由程序控制。

## [伸展平躺](../deskpaw/assets/corgi-sleep-flat.png)

参考图为 corgi-sleep.png。

```text
Use case: stylized-concept. Asset type: one clean photorealistic transparent PNG sprite of the same adult Welsh Corgi for DeskPaw. Input image 1 is the identity and style reference. Preserve this exact small corgi's rich honey-red saddle and ears, white collar and blaze, very short legs with white socks, proportionately big head and ears, black nose, soft fur detail, eyes gently closed, peaceful little smile. Change only the sleeping pose. Same slightly elevated, front three-quarter view, with the head on the LEFT and rump on the RIGHT, parallel with the horizon. Fast asleep lying fully stretched out flat on its SIDE. This is a distinct side sleeper, left cheek on the floor, head horizontal resting on one ear, muzzle and eyes visible towards camera. Both front legs lie relaxed out towards the left, hind legs comfortably extended to the right, a little white chest and belly showing along the bottom edge. A long low horizontal silhouette from its ears to its little outstretched rear paws. No upright sitting or sphinx posture. Full uncut dog from ear tips to paws, wide horizontal framing with margin all around. Soft neutral studio lighting and realistic unoutlined fur edges as in the reference, high resolution. Genuine transparent alpha background. No floor, no drop shadow or painted contact shadow, no blanket, no accessories or text, no scenery, no frame, no other dogs. Only ONE corgi with anatomically correct canine legs.
```

## [蜷成一团](../deskpaw/assets/corgi-sleep-curl.png)

参考图为 corgi-sleep.png。

```text
Use case: stylized-concept. Asset type: one clean photorealistic transparent PNG sprite of the same adult Welsh Corgi for DeskPaw. Input image 1 is the identity and style reference. Preserve this exact small corgi's rich honey-red saddle and ears, white collar and blaze, very short legs with white socks, proportionately big head and ears, black nose, soft fur detail, eyes gently closed, peaceful little smile. Change only the sleeping pose. Same slightly elevated, front three-quarter view, with the head on the LEFT and rump on the RIGHT, parallel with the horizon. Curled up asleep in a tight, cozy cinnamon-roll ball. Its back curves around from the upper left to the right, with its head tucked inward against its hindquarters, nose turned towards its folded white paws near the center. From a slightly higher viewpoint, show the rounded ginger haunch and crescent of the back encircling the compact tucked-in feet. Face with closed eyes still visible in the left half, ears relaxed. The whole silhouette is a compact round oval. Full uncut dog from ear tips to paws, wide horizontal framing with margin all around. Soft neutral studio lighting and realistic unoutlined fur edges as in the reference, high resolution. Genuine transparent alpha background. No floor, no drop shadow or painted contact shadow, no blanket, no accessories or text, no scenery, no frame, no other dogs. Only ONE corgi with anatomically correct canine legs.
```

## [四脚朝天](../deskpaw/assets/corgi-sleep-belly.png)

参考图为 corgi-sleep.png。

```text
Use case: stylized-concept. Asset type: one clean photorealistic transparent PNG sprite of the same adult Welsh Corgi for DeskPaw. Input image 1 is the identity and style reference. Preserve this exact small corgi's rich honey-red saddle and ears, white collar and blaze, very short legs with white socks, proportionately big head and ears, black nose, soft fur detail, eyes gently closed, peaceful little smile. Change only the sleeping pose. Same slightly elevated, front three-quarter view, with the head on the LEFT and rump on the RIGHT, parallel with the horizon. This dog is totally asleep flat on its BACK (supine), white fluffy belly facing the sky. EXACTLY FOUR paws pointing UP into the air, slightly bent and relaxed. Two little white front paws tucked loosely above the chest, the two hind paws raised farther to the right over its hips, silhouetted separately. Splayed soft ears resting along the floor at far left under its upside-down head. Face tipped slightly towards the viewer. Make the belly-up sleeping silhouette instantly readable. Full uncut dog from ear tips to paws, wide horizontal framing with margin all around. Soft neutral studio lighting and realistic unoutlined fur edges as in the reference, high resolution. Genuine transparent alpha background. No floor, no drop shadow or painted contact shadow, no blanket, no accessories or text, no scenery, no frame, no other dogs. Only ONE corgi with anatomically correct canine legs.
```

最终局部修改使用以下提示词。

```text
Use case: precise localized sprite correction. The reference is our adult **male** corgi. Preserve this exact image pixel composition, facial expression, sleeping pose belly-up, four paws relaxed upwards, both ears flat to the left, leg angles and paw pads, proportions, lighting, colors, horizontal wide frame, and transparent alpha edges. The only small change: cover the entire thin pink patch on the lower tummy between the chest and back legs with a continuous thick fluffy coat of soft ivory-white fur matching the chest, realistic short warm white fur in the direction of the rest of his coat. The entire underside should be furry white with no visible pink bare skin, dots, nipples or anatomical details there. Family-friendly cute male dog sprite. No other edits. One complete uncropped dog, genuine transparent PNG background, no floor, no cast shadow, no text or marks.
```

耳位修正采用内置 ImageGen。第一张参考图为原仰睡图，第二张为翻身过渡帧。以下提示词用于最终素材。

```text
A very precise localized anatomical correction to one transparent desktop-pet sprite. Image 1 (corgi-sleep-belly.png) is the EDIT TARGET: our honey-red and white adult male Welsh corgi asleep on his BACK, four paws facing UP. Image 2 (corgi-sleep-turn.png) is an ear-anatomy reference ONLY. Return one photorealistic dog in the exact SUPINE pose, paw positions, camera view, proportions, fur colors, and wide composition of image 1, with exactly two ears correctly attached. In image 1 the two ears incorrectly overlap at the bottom left. REMOVE the extra bottom ear tucked directly beneath the chin completely. Keep the single viewer-left ear attached beside the viewer-left eye resting naturally outward on the ground. Move the missing viewer-right ear to the opposite side of the white forehead stripe: its broad base must visibly grow from the UPPER RIGHT side of the head directly ABOVE the viewer-right closed eye, relaxed tilted up and a little right, with soft pink inner fur and rounded triangular tip, like the upper ear in image 2. There must be ONE large corgi ear on EACH side of the forehead, well separated by the white forehead stripe and the width of the skull. No ears below the cheeks, no third ear, no ears behind the neck. Preserve the exact sleepy happy face with both eyes closed, black nose, white furry tummy, front legs tucked, two hind paws pointing skyward with paw pads visible on the right. Keep the body of image 1 unchanged. Full uncropped dog, head left rump right, generous clear margin around both ears and all paws. True transparent RGBA PNG cutout with high quality fine fur edges, no background, no shadow, no checkerboard pattern, no text or watermark.
```

## [翻身过渡](../deskpaw/assets/corgi-sleep-turn.png)

参考图为 corgi-sleep-flat.png 和四脚朝天初稿。

```text
Use case: stylized-concept. Create ONE clean transparent photorealistic DeskPaw sprite. This is the anatomically intermediate action frame in a sequence of this same sleeping corgi rolling over from its side (reference 1) onto its back (reference 2). Match the same face, proportions, closed eyes and white markings. The dog is exactly HALFWAY through the roll, shoulders and hips tilted 45 degrees onto its back, still mostly lying on its far side. Long body extending from left to right. Head stays on the ground at left as in image 1. Relaxed muzzle slightly turned up toward viewer. Near ear falling sideways. The white furry belly is now facing the viewer diagonally, little front paws lifted and beginning to curl near its chest, the hind legs bent and starting to lift at the right. One rear paw brushes the ground, other rear paw a little higher; paw pads visible towards camera. Exactly four short dog legs, symmetrical anatomy, the rolling dog looks drowsy. Wide horizontal framing with even breathing room, identical viewing position, lighting and realistic fur detail as the references. Whole dog in frame, isolated on true alpha transparency. No floor, ground, motion lines, shadows, writing, accessories or other animals. Never a sprite sheet.
```

最终局部修改使用以下提示词。

```text
Use case: precise localized sprite correction. The reference is our adult **male** corgi. Preserve this exact image pixel composition, facial expression, sleeping pose on his side in mid-roll with the upper hind paw just lifting, head tilted on one ear, leg angles and paw pads, proportions, lighting, colors, horizontal wide frame, and transparent alpha edges. The only small change: cover the entire thin pink patch on the lower tummy between the chest and back legs with a continuous thick fluffy coat of soft ivory-white fur matching the chest, realistic short warm white fur in the direction of the rest of his coat. The entire underside should be furry white with no visible pink bare skin, dots, nipples or anatomical details there. Family-friendly cute male dog sprite. No other edits. One complete uncropped dog, genuine transparent PNG background, no floor, no cast shadow, no text or marks.
```

## [咬住拖鞋](../deskpaw/assets/corgi-chew-slipper.png)

参考图为 corgi.png。

```text
Use case: stylized-concept. A single photorealistic desktop pet game sprite, true transparent background. Match the exact identity, markings and realistic photographic fur of the supplied adult Welsh corgi, red and white with a forehead blaze, short legs, upright ears. Change pose to playfully lying down awake with its head on the LEFT, low elbows, hindquarters on the RIGHT, in the same front three-quarter camera view, entire body visible. Its face glances up with playful mischievous brown eyes as it gnaws its prize, muzzle low between its front paws. A single playful fuzzy turquoise blue house slipper with a cream plush lining, oval open back, padded toe and a small golden embroidered paw print on its toe. Make the shoe clearly recognizable, one slipper only. The corgi grips the soft edge of the slipper between its teeth and pins the padded toe to the floor with one white front paw. The slipper is clearly visible in the foreground. Show its mouth firmly biting, gently compressing the object without injury. Use a clean silhouette including the object, fully in frame with margin left right top bottom. Well-lit soft even studio light; no shadows, scenery, ground, letters, markings on background, captions or borders. One dog, one object.
```

## [拉扯拖鞋](../deskpaw/assets/corgi-chew-slipper-tug.png)

参考图为 corgi-chew-slipper.png。

```text
Use case: precise asset edit. Create a SECOND animation sprite of this male corgi tugging on the very same blue plush slipper with the gold paw embroidery and white lining. Keep ALL composition, body, fur patterns, lighting, perspective and camera framing exactly as in the attached reference. Lock the location of the paws, rump, hindlegs and object on the ground. The ONLY movement: the dog has tightened his bite to vigorously tug upwards: squint his eyes joyfully closed, pull the head up a little, slightly tilt the head in the opposite direction, ears shift with the head, the muzzle tugs up taking a folded-up piece of the slipper's cream soft rim between his teeth, while the blue slipper toe is firmly held down by the same white paw. Keep his adorable face and body instantly recognizable. One whole dog, all ears and paws in frame, same margins around subject. True transparent alpha, realistic fur cutout, no floor, background, shadow, text or motion graphics. Exactly one picture, one dog.
```

## [咬住数据线](../deskpaw/assets/corgi-chew-cable.png)

参考图为 corgi.png。

```text
Use case: stylized-concept. A single photorealistic desktop pet game sprite, true transparent background. Match the exact identity, markings and realistic photographic fur of the supplied adult Welsh corgi, red and white with a forehead blaze, short legs, upright ears. Change pose to playfully lying down awake with its head on the LEFT, low elbows, hindquarters on the RIGHT, in the same front three-quarter camera view, entire body visible. Its face glances up with playful mischievous brown eyes as it gnaws its prize, muzzle low between its front paws. One short loose orange braided USB data cable, completely DISCONNECTED, held by the middle in the dog’s teeth. Clearly show BOTH disconnected ends with their small silver plugs and graphite housings lying loose on the floor in front of the white paws. One USB-A and one USB-C plug. The orange cord loops down from either side of the mouth in a wide U, very visible against the white muzzle, held under one white paw. No socket, no electricity, no device or damage. Show its mouth firmly biting, gently compressing the object without injury. Use a clean silhouette including the object, fully in frame with margin left right top bottom. Well-lit soft even studio light; no shadows, scenery, ground, letters, markings on background, captions or borders. One dog, one object.
```

## [拉起数据线](../deskpaw/assets/corgi-chew-cable-tug.png)

参考图为 corgi-chew-cable.png。

```text
Use case: precise asset edit. Create a SECOND animation sprite of this male corgi tugging on the very same short orange braided USB data cable, both USB ends unplugged and loose on the floor. Keep ALL composition, body, fur patterns, lighting, perspective and camera framing exactly as in the attached reference. Lock the location of the paws, rump, hindlegs and object on the ground. The ONLY movement: the dog has tightened his bite to vigorously tug upwards: squint his eyes joyfully closed, pull the head up a little, slightly tilt the head in the opposite direction, ears shift with the head, the muzzle tugs up taking the center of the orange cord higher with his front teeth, taut cable stretching to the anchored paws, same two unplugged connectors. Keep his adorable face and body instantly recognizable. One whole dog, all ears and paws in frame, same margins around subject. True transparent alpha, realistic fur cutout, no floor, background, shadow, text or motion graphics. Exactly one picture, one dog.
```

最终局部修改使用以下提示词。

```text
Use case: precise localized expression edit, TWO input images. Image 1 is an existing game sprite, Image 2 is our real friendly corgi's face and eye reference. Edit ONLY the eyes and mouth of image 1. Replace the human-looking grin with the exact gentle, innocent canine face of image 2, completely natural dog anatomy. BOTH eyes wide open, soft, round, warm dark brown, large centered pupils and two soft catchlights gazing DIRECTLY at viewer. Sweet, clueless, caught-in-the-act puppy-dog look, irresistibly endearing. No squint, no whites showing, no side eye, no human smile or curled-up lip corners. LIPS CLOSED gently around the orange braided USB cable while pulling it up with both ends still unplugged and identical to input 1. Keep the paws and cable precisely as in image 1. ABSOLUTELY NO TEETH visible, the fluffy muzzle covers all teeth. No tongue. Keep EXACT composition, pose, proportions, brown and white corgi coloring and fur, same full body, paws, ears and objects, framing and margins in image 1, one dog. Keep pure transparent alpha background with no floor, no shadow, no background or words. Studio quality photoreal cutout.
```

## [翻垃圾桶](../deskpaw/assets/corgi-bin.png)

参考图为 corgi.png。

```text
Use case: stylized-concept. A single photorealistic desktop pet game sprite, true transparent background. Match the exact identity, markings and realistic photographic fur of the supplied adult MALE Welsh corgi, red and white with a forehead blaze, short legs, upright ears. Change pose to mischievous play with the head on the LEFT and rump on the RIGHT, three-quarter view, entire body visible. An adorable bright mint-green small cylindrical office wastepaper bin full of clean crumpled white paper balls is tilted toward the corgi, standing on the LEFT. The dog is rummaging inside, bent down with his muzzle clearly inside the open top of the bin, ears up, one white paw over the rim. One loose crumpled paper ball has fallen by the bin. The entire green bin is smaller than his chest, and at least one of the eyes is visible peeking over the rim. No food, no dirt, no garbage mess, no lid. Both pet and object form one compact clear silhouette, fully in frame with margin left right top bottom. Well-lit soft even studio light; no ground, no shadows, scenery, text, markings on background, captions or borders. One dog only.
```

## [叼出纸团](../deskpaw/assets/corgi-bin-prize.png)

参考图为 corgi-bin.png。

```text
Use case: precise asset edit. Create the next single animation sprite of this same mischievous adult male Welsh corgi. Lock the frame margins, camera, body, paws, tail, fur, exact object locations, and colors. Only change his head and the prize: he has just lifted his head a bit to triumphantly hold one big crumpled white paper ball in his mouth above the same mint green waste basket. His left paw still rests on the rim and the bin still leans at the same angle, a single paper ball still on the ground. Happy smug eyes. One dog only, keep entire figure and object visible, comfortable margin above ears, paws unchanged and aligned on same floor line. Same studio light and true alpha transparency. No cast shadow, no scenery, no floor, no text, no sticker outlines.
```

## [低头找饼干](../deskpaw/assets/corgi-snack.png)

参考图为 corgi.png。

```text
Use case: stylized-concept. A single photorealistic desktop pet game sprite, true transparent background. Match the exact identity, markings and realistic photographic fur of the supplied adult MALE Welsh corgi, red and white with a forehead blaze, short legs, upright ears. Change pose to mischievous play with the head on the LEFT and rump on the RIGHT, three-quarter view, entire body visible. The sneaky dog lying low with elbows down, nose just inside an open small upright crimson RED treat pouch by his front paws on the LEFT. A bold cream bone emblem without lettering decorates the front of the open red bag. Two golden bone-shaped dog biscuits peep out the top. One white paw braces the pouch, ears raised, eyes glancing sideways to see if he is being watched. Make the pouch easy to identify even when small. Both pet and object form one compact clear silhouette, fully in frame with margin left right top bottom. Well-lit soft even studio light; no ground, no shadows, scenery, text, markings on background, captions or borders. One dog only.
```

## [叼着饼干抬头](../deskpaw/assets/corgi-snack-prize.png)

参考图为 corgi-snack.png。

```text
Use case: precise asset edit. Create the next single animation sprite of this same mischievous adult male Welsh corgi. Lock the frame margins, camera, body, paws, tail, fur, exact object locations, and colors. Only change his head and the prize: he has lifted his nose a little above the same red treat pouch and grabbed one golden bone-shaped dog biscuit. Show the bone biscuit held horizontally across his teeth, the tips protruding on either side of the muzzle, and his eyes squinting with delight. The paw still braces the upright open bag, same size and shape, no spill. One dog only, keep entire figure and object visible, comfortable margin above ears, paws unchanged and aligned on same floor line. Same studio light and true alpha transparency. No cast shadow, no scenery, no floor, no text, no sticker outlines.
```

最终局部修改使用以下提示词。

```text
Use case: precise localized expression edit, TWO input images. Image 1 is an existing game sprite, Image 2 is our real friendly corgi's face and eye reference. Edit ONLY the eyes and mouth of image 1. Replace the human-looking grin with the exact gentle, innocent canine face of image 2, completely natural dog anatomy. BOTH eyes wide open, soft, round, warm dark brown, large centered pupils and two soft catchlights gazing DIRECTLY at viewer. Sweet, clueless, caught-in-the-act puppy-dog look, irresistibly endearing. No squint, no whites showing, no side eye, no human smile or curled-up lip corners. LIPS CLOSED gently around the horizontal golden bone-shaped biscuit, with both biscuit ends sticking out of either side of the muzzle. Keep the red treat bag, white bone emblem, and the dog's paws precisely as in image 1. ABSOLUTELY NO TEETH visible, the fluffy muzzle covers all teeth. No tongue. Keep EXACT composition, pose, proportions, brown and white corgi coloring and fur, same full body, paws, ears and objects, framing and margins in image 1, one dog. Keep pure transparent alpha background with no floor, no shadow, no background or words. Studio quality photoreal cutout.
```

## 侧躺抬头 · corgi-wake.png

醒来时先侧躺抬头，前爪仍然贴地，再撑起身子。以原始站姿 corgi.png 为毛色与比例基准，参考小八侧躺回头的姿势、侧脸和正脸。内置 ImageGen 生成透明素材，私人参考照片不随项目分发。

```text
Create ONE transparent photographic desktop pet sprite of this exact adult male Pembroke Welsh corgi, waking up on his side. Use the FIRST reference (the existing DeskPaw dog cutout) as the strict model sheet for his coat color, texture, proportions, lighting and realism. Use the SECOND photograph for his very specific side-lying pose and head tilt. References three and four clarify his real face, ear shape and markings. A single full dog on transparent alpha, landscape 3:2. His entire substantial long torso rests horizontally on the floor, rump on the RIGHT, head at LEFT, nose about a quarter of the way across his silhouette. Half-awake he has just lifted his head to look at the viewer with a tiny curious tilt, shoulder barely propped, two short bent white forepaws still resting on the ground, back legs comfortably lying on the side as in the second reference. No sitting, no standing, no stretched long legs. Natural dark almond eyes, calm slightly sleepy, mouth closed, black nose and moderately long white muzzle, narrow slightly irregular white blaze between eyes, broad white collar of fur and chest, white socks, warm honey red tan coat. Exactly two tall naturally rounded triangular ears rooted on opposite sides of skull, subtly splayed. Small natural bobtail. Near-floor three-quarter view. Match the soft neutral even light of the original sprite and fine real fur. No human, no harness or accessories, no background, no props, no floor or cast shadow, no text. No exposed pink belly. Keep every ear tip, paw, and rump entirely inside the frame with a narrow clear transparent margin on all sides. Clean real RGBA silhouette for a desktop companion, no white edge.
```
