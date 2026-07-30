#import <Foundation/Foundation.h>
#import <CoreBluetooth/CoreBluetooth.h>
#import <Security/Security.h>
#import <CommonCrypto/CommonCryptor.h>
#import <CommonCrypto/CommonDigest.h>
#import <CommonCrypto/CommonHMAC.h>

static NSString *const kDefaultScaleName = @"HUAWEI Scale 3 Pro";
static NSString *const kDefaultScaleMAC = @"";

static NSString *const kServiceHandshake = @"181C";
static NSString *const kServiceTime = @"1805";
static NSString *const kServiceBody = @"181B";
static NSString *const kServiceWeight = @"181D";

static NSString *const kRequestIdentifyUUID = @"02B2A08E-F8B0-4047-B1FD-F4E0EFEEE679";
static NSString *const kIdentifyUUID = @"32330A04-15D9-421A-91C5-2A2D5C7525C9";
static NSString *const kSecretKeyUUID = @"A3D330F8-B84F-4F48-A78C-F8D1E33B597A";
static NSString *const kUserInfoUUID = @"8CC61D7D-66C0-4802-89C3-38C5A163592E";
static NSString *const kBankInfoUUID = @"42596CBE-D291-4DA3-8CA6-D1AE5D1C9174";
static NSString *const kHeartbeatUUID = @"BFC36F6E-4150-4A4B-9052-3D359E52962E";
static NSString *const kScaleStateUUID = @"BA216311-1787-472B-BEF6-3EB29E62293E";
static NSString *const kMeasureResultUUID = @"B7DA53EE-6EF5-4467-9485-0EAE498D7417";
static NSString *const kStartMeasureUUID = @"46797C17-D639-488D-9476-4789E8472878";
static NSString *const kCurrentTimeUUID = @"2A2B";
static NSString *const kBodyCompositionUUID = @"2A9C";
static NSString *const kWeightMeasurementUUID = @"2A9D";

static const uint8_t kCAK[16] = {
    0x90, 0xB9, 0x6E, 0xCA, 0x29, 0x7E, 0xF7, 0x87,
    0x17, 0xE6, 0x6E, 0x49, 0x10, 0x84, 0xD3, 0xF8
};

static NSString *Hex(NSData *data) {
    if (!data) return @"";
    const uint8_t *bytes = data.bytes;
    NSMutableString *result = [NSMutableString stringWithCapacity:data.length * 2];
    for (NSUInteger i = 0; i < data.length; i++) {
        [result appendFormat:@"%02x", bytes[i]];
    }
    return result;
}

static NSArray<NSNumber *> *SixUInt16(const uint8_t *bytes, NSUInteger offset) {
    NSMutableArray<NSNumber *> *values = [NSMutableArray arrayWithCapacity:6];
    for (NSUInteger index = 0; index < 6; index++) {
        NSUInteger cursor = offset + index * 2;
        uint16_t value = (uint16_t)(bytes[cursor] | (bytes[cursor + 1] << 8));
        [values addObject:@(value)];
    }
    return values;
}

static NSDictionary *NamedImpedance(NSArray<NSNumber *> *raw) {
    static NSArray<NSString *> *names;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        names = @[
            @"left_foot_to_right_foot",
            @"left_hand_to_right_hand",
            @"left_hand_to_left_foot",
            @"left_hand_to_right_foot",
            @"right_hand_to_left_foot",
            @"right_hand_to_right_foot"
        ];
    });
    NSMutableDictionary *result = [NSMutableDictionary dictionaryWithCapacity:6];
    for (NSUInteger index = 0; index < MIN(raw.count, names.count); index++) {
        result[names[index]] = @([raw[index] doubleValue] / 10.0);
    }
    return result;
}

static NSDictionary *SegmentResistance(NSArray<NSNumber *> *raw) {
    if (raw.count != 6) return @{};
    double m0 = [raw[0] doubleValue] / 10.0;
    double m1 = [raw[1] doubleValue] / 10.0;
    double m2 = [raw[2] doubleValue] / 10.0;
    double m3 = [raw[3] doubleValue] / 10.0;
    double m4 = [raw[4] doubleValue] / 10.0;
    double m5 = [raw[5] doubleValue] / 10.0;

    // Five-segment series model inferred from the six measured endpoint paths.
    double leftLeg = (m0 + m2 - m3) / 2.0;
    double rightLeg = (m0 - m2 + m3) / 2.0;
    double leftArm = (m1 + m2 - m4) / 2.0;
    double rightArm = (m1 - m2 + m4) / 2.0;
    double trunk = ((m2 - leftArm - leftLeg) +
                    (m3 - leftArm - rightLeg) +
                    (m4 - rightArm - leftLeg) +
                    (m5 - rightArm - rightLeg)) / 4.0;
    return @{
        @"left_arm_ohm": @(leftArm),
        @"right_arm_ohm": @(rightArm),
        @"trunk_ohm": @(trunk),
        @"left_leg_ohm": @(leftLeg),
        @"right_leg_ohm": @(rightLeg),
        @"arm_asymmetry_ohm": @(leftArm - rightArm),
        @"leg_asymmetry_ohm": @(leftLeg - rightLeg)
    };
}

static NSData *DataFromHex(NSString *hex) {
    NSString *clean = [[hex stringByReplacingOccurrencesOfString:@":" withString:@""]
                       stringByReplacingOccurrencesOfString:@" " withString:@""];
    if (clean.length % 2 != 0) return nil;
    NSMutableData *data = [NSMutableData dataWithCapacity:clean.length / 2];
    for (NSUInteger i = 0; i < clean.length; i += 2) {
        unsigned int value = 0;
        NSString *pair = [clean substringWithRange:NSMakeRange(i, 2)];
        if (![[NSScanner scannerWithString:pair] scanHexInt:&value]) return nil;
        uint8_t byte = (uint8_t)value;
        [data appendBytes:&byte length:1];
    }
    return data;
}

static NSData *SHA256(NSData *data) {
    uint8_t digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.bytes, (CC_LONG)data.length, digest);
    return [NSData dataWithBytes:digest length:sizeof(digest)];
}

static NSData *HMACSHA256(NSData *key, NSData *data) {
    uint8_t digest[CC_SHA256_DIGEST_LENGTH];
    CCHmac(kCCHmacAlgSHA256, key.bytes, key.length, data.bytes, data.length, digest);
    return [NSData dataWithBytes:digest length:sizeof(digest)];
}

static NSData *AuthToken(NSData *randA, NSData *randB, NSString *factor) {
    NSMutableData *key = [NSMutableData dataWithBytes:kCAK length:sizeof(kCAK)];
    [key appendData:[factor dataUsingEncoding:NSASCIIStringEncoding]];

    NSMutableData *randoms = [NSMutableData dataWithData:randA];
    [randoms appendData:randB];
    NSData *derived = HMACSHA256(key, randoms);
    return HMACSHA256(derived, randoms);
}

static NSData *RandomBytes(NSUInteger length) {
    NSMutableData *data = [NSMutableData dataWithLength:length];
    OSStatus status = SecRandomCopyBytes(kSecRandomDefault, length, data.mutableBytes);
    return status == errSecSuccess ? data : nil;
}

static NSData *AESCTR(NSData *input, NSData *key, NSData *iv) {
    if (key.length != kCCKeySizeAES128 || iv.length != kCCBlockSizeAES128) return nil;
    CCCryptorRef cryptor = NULL;
    CCCryptorStatus status = CCCryptorCreateWithMode(
        kCCEncrypt,
        kCCModeCTR,
        kCCAlgorithmAES,
        ccNoPadding,
        iv.bytes,
        key.bytes,
        key.length,
        NULL,
        0,
        0,
        kCCModeOptionCTR_BE,
        &cryptor
    );
    if (status != kCCSuccess || !cryptor) return nil;

    NSMutableData *output = [NSMutableData dataWithLength:input.length + kCCBlockSizeAES128];
    size_t moved = 0;
    status = CCCryptorUpdate(
        cryptor,
        input.bytes,
        input.length,
        output.mutableBytes,
        output.length,
        &moved
    );
    CCCryptorRelease(cryptor);
    if (status != kCCSuccess) return nil;
    output.length = moved;
    return output;
}

static NSData *RootKeyForMAC(NSString *mac) {
    static const uint8_t c[16] = {
        0xCA, 0x49, 0x46, 0xD0, 0x61, 0xC9, 0xFE, 0x53,
        0x4F, 0x60, 0x44, 0xF9, 0x30, 0xEB, 0xB6, 0x9B
    };
    static const uint8_t d[16] = {
        0xFB, 0xCE, 0x6E, 0x2B, 0x4B, 0xAF, 0x80, 0xED,
        0x96, 0x9B, 0xA2, 0x6B, 0x4A, 0x4B, 0x93, 0x25
    };

    NSString *normalized = [[[mac uppercaseString]
                             stringByReplacingOccurrencesOfString:@":" withString:@""]
                            stringByReplacingOccurrencesOfString:@"-" withString:@""];
    if (normalized.length != 12) return nil;
    NSString *macInputString = [normalized stringByAppendingString:@"0000"];
    NSData *macInput = [macInputString dataUsingEncoding:NSASCIIStringEncoding];
    if (macInput.length != 16) return nil;

    uint8_t temp[16];
    for (NSUInteger i = 0; i < sizeof(temp); i++) {
        temp[i] = (uint8_t)(((uint8_t)(c[i] << 4)) ^ d[i]);
    }
    NSData *hash = SHA256([NSData dataWithBytes:temp length:sizeof(temp)]);
    const uint8_t *hashBytes = hash.bytes;
    const uint8_t *macBytes = macInput.bytes;
    uint8_t rootInput[16];
    for (NSUInteger i = 0; i < sizeof(rootInput); i++) {
        rootInput[i] = (uint8_t)((hashBytes[i] >> 6) ^ macBytes[i]);
    }
    NSData *rootHash = SHA256([NSData dataWithBytes:rootInput length:sizeof(rootInput)]);
    return [rootHash subdataWithRange:NSMakeRange(0, 16)];
}

static uint16_t CRC16Huawei(const uint8_t *bytes, NSUInteger length) {
    uint16_t crc = 0;
    for (NSUInteger i = 0; i < length; i++) {
        crc ^= (uint16_t)bytes[i] << 8;
        for (NSUInteger bit = 0; bit < 8; bit++) {
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021)
                                 : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

static NSArray<NSData *> *HuaweiFrames(uint8_t head, NSData *payload) {
    NSUInteger payloadLength = payload.length;
    NSUInteger count = MAX((NSUInteger)1, (payloadLength + 14) / 15);
    if (count > 16) return @[];

    NSMutableArray<NSData *> *frames = [NSMutableArray arrayWithCapacity:count];
    const uint8_t *payloadBytes = payload.bytes;
    for (NSUInteger index = 0; index < count; index++) {
        NSUInteger offset = index * 15;
        NSUInteger chunkLength = MIN((NSUInteger)15, payloadLength - MIN(offset, payloadLength));
        NSMutableData *frame = [NSMutableData dataWithLength:chunkLength + 5];
        uint8_t *bytes = frame.mutableBytes;
        bytes[0] = head;
        bytes[1] = (uint8_t)(chunkLength + 3);
        bytes[2] = (uint8_t)((((count - 1) & 0x0F) << 4) | (index & 0x0F));
        if (chunkLength) memcpy(bytes + 3, payloadBytes + offset, chunkLength);

        // The Huawei sender computes CRC-16/0x1021 over the whole allocated
        // frame while the two trailing CRC bytes are still zero.
        uint16_t crc = CRC16Huawei(bytes, frame.length);
        bytes[frame.length - 2] = (uint8_t)(crc & 0xFF);
        bytes[frame.length - 1] = (uint8_t)(crc >> 8);
        [frames addObject:frame];
    }
    return frames;
}

static BOOL UUIDEquals(CBUUID *uuid, NSString *text) {
    return [uuid isEqual:[CBUUID UUIDWithString:text]];
}

static NSString *JSONString(NSDictionary *dictionary) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:dictionary options:0 error:nil];
    return data ? [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] : @"{}";
}

static NSData *CurrentScaleTime(void) {
    NSDateComponents *parts = [[NSCalendar currentCalendar]
        components:(NSCalendarUnitYear | NSCalendarUnitMonth | NSCalendarUnitDay |
                    NSCalendarUnitHour | NSCalendarUnitMinute | NSCalendarUnitSecond)
          fromDate:[NSDate date]];
    NSInteger quarterHours = [[NSTimeZone localTimeZone] secondsFromGMT] / (15 * 60);
    uint8_t zone = quarterHours >= 0
        ? (uint8_t)(0x80 | (quarterHours & 0x3F))
        : (uint8_t)(0x40 | ((-quarterHours) & 0x3F));
    uint16_t year = (uint16_t)parts.year;
    const uint8_t bytes[8] = {
        (uint8_t)(year & 0xFF),
        (uint8_t)(year >> 8),
        (uint8_t)parts.month,
        (uint8_t)parts.day,
        (uint8_t)parts.hour,
        (uint8_t)parts.minute,
        (uint8_t)parts.second,
        zone
    };
    return [NSData dataWithBytes:bytes length:sizeof(bytes)];
}

static BOOL RunSelfTest(void) {
    NSData *randA = DataFromHex(@"6b6d5573006ad5d2006bac660059d51c");
    NSData *randB = DataFromHex(@"47d102d7c21eafba8309b7fb748e4ce8");
    NSString *expectedTokenB = @"474788419387574c6413263090962591ef4a9d1c4d4a9e79a5be037383844729";
    BOOL tokenOK = [Hex(AuthToken(randA, randB, @"1123")) isEqualToString:expectedTokenB];

    NSData *root = RootKeyForMAC(@"5C:CA:D3:BC:6E:C0");
    BOOL rootOK = [Hex(root) isEqualToString:@"d3ae8d2b4ae2cd9c9f4fcc96ead105f0"];

    NSData *encryptedWorkPacket = DataFromHex(
        @"e90533a10050b309917e06382e5c116c"
         "885cf455ae37ac70eaf2a393cb39bf48"
    );
    NSData *iv = [encryptedWorkPacket subdataWithRange:NSMakeRange(0, 16)];
    NSData *ciphertext = [encryptedWorkPacket subdataWithRange:NSMakeRange(16, 16)];
    NSData *workKey = AESCTR(ciphertext, root, iv);
    BOOL aesOK = [Hex(workKey) isEqualToString:@"6c377437347879356337783277617266"];

    NSArray<NSData *> *emptyFrames = HuaweiFrames(0xDB, [NSData data]);
    BOOL emptyCRCOK = emptyFrames.count == 1 &&
        [Hex(emptyFrames.firstObject) isEqualToString:@"db0300c140"];
    NSMutableData *identifyPayload = [NSMutableData dataWithData:randB];
    [identifyPayload appendData:DataFromHex(expectedTokenB)];
    NSArray<NSData *> *identifyFrames = HuaweiFrames(0xDB, identifyPayload);
    BOOL multiCRCOK = identifyFrames.count == 4 &&
        [Hex(identifyFrames.firstObject)
            isEqualToString:@"db123047d102d7c21eafba8309b7fb748e4cfd80"] &&
        [Hex(identifyFrames.lastObject) isEqualToString:@"db0633844729332c"];

    NSDictionary *result = @{
        @"self_test": @YES,
        @"auth_token": @(tokenOK),
        @"root_key": @(rootOK),
        @"aes_ctr": @(aesOK),
        @"aes_ctr_actual": Hex(workKey),
        @"crc_empty": @(emptyCRCOK),
        @"crc_fragmented": @(multiCRCOK)
    };
    printf("%s\n", JSONString(result).UTF8String);
    return tokenOK && rootOK && aesOK && emptyCRCOK && multiCRCOK;
}

typedef NS_ENUM(NSInteger, ScaleStage) {
    ScaleStageScanning = 0,
    ScaleStageDiscovering,
    ScaleStageRequestingRandom,
    ScaleStageVerifyingIdentity,
    ScaleStageSettingWorkKey,
    ScaleStageMeasuring
};

@interface HuaweiScaleConnector : NSObject <CBCentralManagerDelegate, CBPeripheralDelegate>
@property(nonatomic, strong) CBCentralManager *central;
@property(nonatomic, strong) CBPeripheral *scale;
@property(nonatomic, copy) NSString *targetName;
@property(nonatomic, copy) NSString *deviceMAC;
@property(nonatomic) NSTimeInterval timeout;
@property(nonatomic) ScaleStage stage;
@property(nonatomic) BOOL handshakeStarted;
@property(nonatomic) BOOL startSent;
@property(nonatomic) BOOL bindSent;
@property(nonatomic) BOOL measureOnly;
@property(nonatomic) BOOL exitAfterMeasurement;
@property(nonatomic) NSUInteger measurementCount;
@property(nonatomic) NSInteger profileSex;
@property(nonatomic) NSInteger profileAge;
@property(nonatomic) NSInteger profileHeightCM;
@property(nonatomic) double profileWeightKG;

@property(nonatomic, strong) CBCharacteristic *requestIdentify;
@property(nonatomic, strong) CBCharacteristic *identify;
@property(nonatomic, strong) CBCharacteristic *secretKey;
@property(nonatomic, strong) CBCharacteristic *userInfo;
@property(nonatomic, strong) CBCharacteristic *bankInfo;
@property(nonatomic, strong) CBCharacteristic *heartbeat;
@property(nonatomic, strong) CBCharacteristic *scaleState;
@property(nonatomic, strong) CBCharacteristic *measureResult;
@property(nonatomic, strong) CBCharacteristic *startMeasure;
@property(nonatomic, strong) CBCharacteristic *currentTime;
@property(nonatomic, strong) CBCharacteristic *bodyComposition;
@property(nonatomic, strong) CBCharacteristic *weightMeasurement;

@property(nonatomic, strong) NSMutableDictionary<NSString *, NSMutableData *> *receiveBuffers;
@property(nonatomic, strong) NSData *randA;
@property(nonatomic, strong) NSData *randB;
@property(nonatomic, strong) NSData *workKey;
@property(nonatomic, strong) NSTimer *heartbeatTimer;
@end

@implementation HuaweiScaleConnector

- (instancetype)initWithName:(NSString *)name
                         mac:(NSString *)mac
                     timeout:(NSTimeInterval)timeout
                 measureOnly:(BOOL)measureOnly
        exitAfterMeasurement:(BOOL)exitAfterMeasurement
                  profileSex:(NSInteger)profileSex
                         age:(NSInteger)age
                    heightCM:(NSInteger)heightCM
                    weightKG:(double)weightKG {
    self = [super init];
    if (self) {
        _targetName = [name copy];
        _deviceMAC = [mac copy];
        _timeout = timeout;
        _measureOnly = measureOnly;
        _exitAfterMeasurement = exitAfterMeasurement;
        _profileSex = profileSex;
        _profileAge = age;
        _profileHeightCM = heightCM;
        _profileWeightKG = weightKG;
        _stage = ScaleStageScanning;
        _receiveBuffers = [NSMutableDictionary dictionary];
        _central = [[CBCentralManager alloc] initWithDelegate:self queue:dispatch_get_main_queue()];

        dispatch_after(
            dispatch_time(DISPATCH_TIME_NOW, (int64_t)(timeout * NSEC_PER_SEC)),
            dispatch_get_main_queue(),
            ^{
                NSDictionary *event = @{
                    @"event": @"timeout",
                    @"seconds": @(self.timeout),
                    @"measurements": @(self.measurementCount)
                };
                printf("%s\n", JSONString(event).UTF8String);
                fflush(stdout);
                if (self.scale) [self.central cancelPeripheralConnection:self.scale];
                exit(self.measurementCount > 0 ? 0 : 8);
            }
        );
    }
    return self;
}

- (void)emit:(NSString *)event values:(NSDictionary *)values {
    NSMutableDictionary *message = [NSMutableDictionary dictionaryWithDictionary:values ?: @{}];
    message[@"event"] = event;
    printf("%s\n", JSONString(message).UTF8String);
    fflush(stdout);
}

- (void)fail:(NSString *)reason code:(int)code {
    [self emit:@"error" values:@{@"reason": reason ?: @"unknown"}];
    if (self.scale) [self.central cancelPeripheralConnection:self.scale];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 100 * NSEC_PER_MSEC),
                   dispatch_get_main_queue(), ^{ exit(code); });
}

- (void)centralManagerDidUpdateState:(CBCentralManager *)central {
    if (central.state != CBManagerStatePoweredOn) {
        [self fail:[NSString stringWithFormat:@"Bluetooth state %ld", (long)central.state] code:2];
        return;
    }
    [self emit:@"scanning" values:@{@"name": self.targetName, @"mac": self.deviceMAC}];
    [central scanForPeripheralsWithServices:nil
                                    options:@{CBCentralManagerScanOptionAllowDuplicatesKey: @NO}];
}

- (void)centralManager:(CBCentralManager *)central
 didDiscoverPeripheral:(CBPeripheral *)peripheral
     advertisementData:(NSDictionary<NSString *, id> *)advertisementData
                  RSSI:(NSNumber *)RSSI {
    NSString *name = advertisementData[CBAdvertisementDataLocalNameKey] ?: peripheral.name ?: @"";
    if (![name containsString:self.targetName]) return;

    [central stopScan];
    self.scale = peripheral;
    self.scale.delegate = self;
    [self emit:@"found" values:@{
        @"name": name,
        @"rssi": RSSI,
        @"corebluetooth_id": peripheral.identifier.UUIDString
    }];
    [central connectPeripheral:peripheral options:nil];
}

- (void)centralManager:(CBCentralManager *)central didConnectPeripheral:(CBPeripheral *)peripheral {
    self.stage = ScaleStageDiscovering;
    [self emit:@"connected" values:@{@"name": peripheral.name ?: @""}];
    [peripheral discoverServices:@[
        [CBUUID UUIDWithString:kServiceHandshake],
        [CBUUID UUIDWithString:kServiceTime],
        [CBUUID UUIDWithString:kServiceBody],
        [CBUUID UUIDWithString:kServiceWeight]
    ]];
}

- (void)centralManager:(CBCentralManager *)central
 didFailToConnectPeripheral:(CBPeripheral *)peripheral
                 error:(NSError *)error {
    [self fail:error.localizedDescription ?: @"connection failed" code:3];
}

- (void)centralManager:(CBCentralManager *)central
 didDisconnectPeripheral:(CBPeripheral *)peripheral
              timestamp:(CFAbsoluteTime)timestamp
         isReconnecting:(BOOL)isReconnecting
                  error:(NSError *)error {
    [self.heartbeatTimer invalidate];
    [self emit:@"disconnected" values:@{
        @"reason": error.localizedDescription ?: @"",
        @"measurements": @(self.measurementCount)
    }];
    if (self.measurementCount == 0 && self.stage != ScaleStageScanning) exit(7);
}

- (void)peripheral:(CBPeripheral *)peripheral didDiscoverServices:(NSError *)error {
    if (error) {
        [self fail:error.localizedDescription code:4];
        return;
    }
    for (CBService *service in peripheral.services) {
        [peripheral discoverCharacteristics:nil forService:service];
    }
}

- (void)peripheral:(CBPeripheral *)peripheral
 didDiscoverCharacteristicsForService:(CBService *)service
             error:(NSError *)error {
    if (error) {
        [self fail:error.localizedDescription code:4];
        return;
    }

    for (CBCharacteristic *characteristic in service.characteristics) {
        if (UUIDEquals(characteristic.UUID, kRequestIdentifyUUID)) self.requestIdentify = characteristic;
        else if (UUIDEquals(characteristic.UUID, kIdentifyUUID)) self.identify = characteristic;
        else if (UUIDEquals(characteristic.UUID, kSecretKeyUUID)) self.secretKey = characteristic;
        else if (UUIDEquals(characteristic.UUID, kUserInfoUUID)) self.userInfo = characteristic;
        else if (UUIDEquals(characteristic.UUID, kBankInfoUUID)) self.bankInfo = characteristic;
        else if (UUIDEquals(characteristic.UUID, kHeartbeatUUID)) self.heartbeat = characteristic;
        else if (UUIDEquals(characteristic.UUID, kScaleStateUUID)) self.scaleState = characteristic;
        else if (UUIDEquals(characteristic.UUID, kMeasureResultUUID)) self.measureResult = characteristic;
        else if (UUIDEquals(characteristic.UUID, kStartMeasureUUID)) self.startMeasure = characteristic;
        else if (UUIDEquals(characteristic.UUID, kCurrentTimeUUID)) self.currentTime = characteristic;
        else if (UUIDEquals(characteristic.UUID, kBodyCompositionUUID)) self.bodyComposition = characteristic;
        else if (UUIDEquals(characteristic.UUID, kWeightMeasurementUUID)) self.weightMeasurement = characteristic;

        if (characteristic.properties &
            (CBCharacteristicPropertyNotify | CBCharacteristicPropertyIndicate)) {
            [peripheral setNotifyValue:YES forCharacteristic:characteristic];
        }
    }
    [self tryStartHandshake];
}

- (void)peripheral:(CBPeripheral *)peripheral
 didUpdateNotificationStateForCharacteristic:(CBCharacteristic *)characteristic
             error:(NSError *)error {
    if (error) {
        [self emit:@"notify_error" values:@{
            @"uuid": characteristic.UUID.UUIDString,
            @"reason": error.localizedDescription
        }];
    }
    [self tryStartHandshake];
}

- (BOOL)requiredNotificationsReady {
    NSArray<CBCharacteristic *> *required = @[
        self.requestIdentify ?: (id)[NSNull null],
        self.identify ?: (id)[NSNull null],
        self.secretKey ?: (id)[NSNull null],
        self.startMeasure ?: (id)[NSNull null]
    ];
    for (id item in required) {
        if (item == [NSNull null]) return NO;
        CBCharacteristic *characteristic = item;
        if ((characteristic.properties &
             (CBCharacteristicPropertyNotify | CBCharacteristicPropertyIndicate)) &&
            !characteristic.isNotifying) return NO;
    }
    return self.heartbeat != nil && self.measureResult != nil;
}

- (void)tryStartHandshake {
    if (self.handshakeStarted || ![self requiredNotificationsReady]) return;
    self.handshakeStarted = YES;
    self.stage = ScaleStageRequestingRandom;
    [self emit:@"handshake_start" values:@{}];
    [self sendPayload:[NSData data] head:0xDB characteristic:self.requestIdentify label:@"request_random"];
}

- (void)sendPayload:(NSData *)payload
               head:(uint8_t)head
     characteristic:(CBCharacteristic *)characteristic
              label:(NSString *)label {
    if (!characteristic) {
        [self fail:[NSString stringWithFormat:@"missing characteristic for %@", label] code:5];
        return;
    }
    NSArray<NSData *> *frames = HuaweiFrames(head, payload ?: [NSData data]);
    if (frames.count == 0) {
        [self fail:[NSString stringWithFormat:@"payload too large for %@", label] code:5];
        return;
    }

    CBCharacteristicWriteType writeType =
        (characteristic.properties & CBCharacteristicPropertyWriteWithoutResponse)
            ? CBCharacteristicWriteWithoutResponse
            : CBCharacteristicWriteWithResponse;
    if (![label isEqualToString:@"heartbeat"]) {
        [self emit:@"send" values:@{
            @"label": label,
            @"uuid": characteristic.UUID.UUIDString,
            @"head": [NSString stringWithFormat:@"%02x", head],
            @"payload_bytes": @(payload.length),
            @"frames": @(frames.count)
        }];
    }
    for (NSUInteger i = 0; i < frames.count; i++) {
        NSData *frame = frames[i];
        dispatch_after(
            dispatch_time(DISPATCH_TIME_NOW, (int64_t)(i * 15 * NSEC_PER_MSEC)),
            dispatch_get_main_queue(),
            ^{
                [self.scale writeValue:frame forCharacteristic:characteristic type:writeType];
            }
        );
    }
}

- (void)peripheral:(CBPeripheral *)peripheral
 didWriteValueForCharacteristic:(CBCharacteristic *)characteristic
             error:(NSError *)error {
    if (error) {
        [self emit:@"write_error" values:@{
            @"uuid": characteristic.UUID.UUIDString,
            @"reason": error.localizedDescription
        }];
    }
}

- (void)peripheral:(CBPeripheral *)peripheral
 didUpdateValueForCharacteristic:(CBCharacteristic *)characteristic
             error:(NSError *)error {
    if (error || !characteristic.value) {
        [self emit:@"receive_error" values:@{
            @"uuid": characteristic.UUID.UUIDString,
            @"reason": error.localizedDescription ?: @"empty value"
        }];
        return;
    }
    if (characteristic == self.weightMeasurement) {
        [self handleStandardWeight:characteristic.value];
        return;
    }
    if (characteristic == self.bodyComposition) {
        [self emit:@"body_composition_raw" values:@{@"hex": Hex(characteristic.value)}];
        return;
    }
    [self consumeFrame:characteristic.value fromCharacteristic:characteristic];
}

- (void)consumeFrame:(NSData *)frame fromCharacteristic:(CBCharacteristic *)characteristic {
    const uint8_t *bytes = frame.bytes;
    if (frame.length < 5) {
        [self emit:@"short_frame" values:@{
            @"uuid": characteristic.UUID.UUIDString,
            @"hex": Hex(frame)
        }];
        return;
    }
    NSUInteger declaredLength = bytes[1];
    NSUInteger expectedLength = declaredLength + 2;
    if (expectedLength > frame.length || declaredLength < 3) {
        [self emit:@"invalid_frame" values:@{
            @"uuid": characteristic.UUID.UUIDString,
            @"hex": Hex(frame)
        }];
        return;
    }

    uint8_t head = bytes[0];
    uint8_t packageInfo = bytes[2];
    NSUInteger finalIndex = (packageInfo >> 4) & 0x0F;
    NSUInteger index = packageInfo & 0x0F;
    NSUInteger chunkLength = declaredLength - 3;
    NSString *key = characteristic.UUID.UUIDString;

    if (index == 0 || !self.receiveBuffers[key]) {
        self.receiveBuffers[key] = [NSMutableData data];
    }
    NSMutableData *buffer = self.receiveBuffers[key];
    if (chunkLength) [buffer appendBytes:bytes + 3 length:chunkLength];
    if (index != finalIndex) return;

    NSData *payload = [buffer copy];
    [self.receiveBuffers removeObjectForKey:key];
    [self handlePayload:payload head:head characteristic:characteristic];
}

- (void)handlePayload:(NSData *)payload
                 head:(uint8_t)head
       characteristic:(CBCharacteristic *)characteristic {
    [self emit:@"receive" values:@{
        @"uuid": characteristic.UUID.UUIDString,
        @"head": [NSString stringWithFormat:@"%02x", head],
        @"payload_bytes": @(payload.length),
        @"hex": Hex(payload)
    }];

    if (characteristic == self.requestIdentify &&
        self.stage == ScaleStageRequestingRandom &&
        payload.length >= 16) {
        // Newer scales append a one-byte capability/extension flag after the
        // 16-byte challenge. It is not part of randA.
        self.randA = [payload subdataWithRange:NSMakeRange(0, 16)];
        self.randB = RandomBytes(16);
        if (!self.randB) {
            [self fail:@"could not generate random B" code:6];
            return;
        }
        NSData *tokenB = AuthToken(self.randA, self.randB, @"1123");
        NSMutableData *identifyPayload = [NSMutableData dataWithData:self.randB];
        [identifyPayload appendData:tokenB];
        self.stage = ScaleStageVerifyingIdentity;
        [self sendPayload:identifyPayload head:0xDB characteristic:self.identify label:@"identify_host"];
        return;
    }

    if (characteristic == self.identify &&
        self.stage == ScaleStageVerifyingIdentity &&
        payload.length == 32) {
        NSData *expectedTokenA = AuthToken(self.randA, self.randB, @"9856");
        if (![payload isEqualToData:expectedTokenA]) {
            [self fail:@"scale identity token mismatch" code:6];
            return;
        }
        [self emit:@"identity_verified" values:@{}];

        NSData *rootKey = RootKeyForMAC(self.deviceMAC);
        NSData *iv = RandomBytes(16);
        self.workKey = RandomBytes(16);
        if (!rootKey || !iv || !self.workKey) {
            [self fail:@"invalid MAC or random generation failed" code:6];
            return;
        }
        NSData *encryptedWorkKey = AESCTR(self.workKey, rootKey, iv);
        if (!encryptedWorkKey) {
            [self fail:@"work-key encryption failed" code:6];
            return;
        }
        NSMutableData *secretPayload = [NSMutableData dataWithData:iv];
        [secretPayload appendData:encryptedWorkKey];
        self.stage = ScaleStageSettingWorkKey;
        [self sendPayload:secretPayload head:0xDC characteristic:self.secretKey label:@"set_work_key"];
        return;
    }

    if (characteristic == self.secretKey &&
        self.stage == ScaleStageSettingWorkKey &&
        payload.length >= 1) {
        const uint8_t *status = payload.bytes;
        if (status[0] != 0) {
            [self fail:[NSString stringWithFormat:@"scale rejected work key: %u", status[0]]
                  code:6];
            return;
        }
        self.stage = ScaleStageMeasuring;
        [self emit:@"authenticated" values:@{}];
        if (self.currentTime) {
            [self sendPayload:CurrentScaleTime()
                         head:0xDB
               characteristic:self.currentTime
                        label:@"sync_time"];
        }
        if (!self.measureOnly && [self hasCompleteProfile] && self.userInfo) {
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 120 * NSEC_PER_MSEC),
                           dispatch_get_main_queue(), ^{ [self sendLocalBindRequest]; });
        } else {
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 300 * NSEC_PER_MSEC),
                           dispatch_get_main_queue(), ^{ [self beginMeasurement]; });
        }
        return;
    }

    if (characteristic == self.bankInfo) {
        NSData *logicalPayload = payload;
        if (head == 0xCD) logicalPayload = [self decryptEnvelope:payload];
        if (!logicalPayload || logicalPayload.length < 1) {
            [self emit:@"bind_response_invalid" values:@{@"hex": Hex(payload)}];
            return;
        }
        const uint8_t *status = logicalPayload.bytes;
        NSMutableDictionary *bindResult = [NSMutableDictionary dictionaryWithDictionary:@{
            @"status": @(status[0]),
            @"raw": Hex(logicalPayload)
        }];
        if (logicalPayload.length >= 3) {
            uint16_t rawWeight = (uint16_t)(status[1] | (status[2] << 8));
            bindResult[@"weight_kg"] = @((double)rawWeight / 100.0);
        }
        if (logicalPayload.length >= 15) {
            NSArray<NSNumber *> *low = SixUInt16(status, 3);
            bindResult[@"low_frequency_impedance_raw"] = low;
            bindResult[@"low_frequency_impedance_ohm"] = NamedImpedance(low);
            bindResult[@"low_frequency_segments"] = SegmentResistance(low);
            if (logicalPayload.length >= 27) {
                NSArray<NSNumber *> *high = SixUInt16(status, 15);
                bindResult[@"high_frequency_impedance_raw"] = high;
                bindResult[@"high_frequency_impedance_ohm"] = NamedImpedance(high);
                bindResult[@"high_frequency_segments"] = SegmentResistance(high);
            }
        }
        [self emit:@"bind_response" values:bindResult];
        if (status[0] == 0) {
            [self emit:@"local_bind_saved" values:@{@"cloud_account": @NO}];
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 100 * NSEC_PER_MSEC),
                           dispatch_get_main_queue(), ^{ [self sendUserProfile]; });
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 650 * NSEC_PER_MSEC),
                           dispatch_get_main_queue(), ^{ [self beginMeasurement]; });
        } else {
            [self emit:@"local_bind_rejected" values:@{@"status": @(status[0])}];
        }
        return;
    }

    if (characteristic == self.userInfo && payload.length >= 1) {
        const uint8_t *status = payload.bytes;
        if (status[0] == 0) {
            [self emit:@"profile_saved" values:@{@"local_only": @YES}];
        } else {
            [self emit:@"profile_rejected" values:@{@"status": @(status[0])}];
        }
        return;
    }

    if (head == 0xCD && self.stage == ScaleStageMeasuring) {
        [self handleEncryptedMeasurement:payload characteristic:characteristic];
    }
}

- (BOOL)hasCompleteProfile {
    return self.profileSex >= 0 && self.profileAge >= 5 && self.profileAge <= 120 &&
           self.profileHeightCM >= 80 && self.profileHeightCM <= 250 &&
           self.profileWeightKG >= 10.0 && self.profileWeightKG <= 300.0;
}

- (void)sendEncryptedPlaintext:(NSData *)plaintext
                characteristic:(CBCharacteristic *)characteristic
                         label:(NSString *)label {
    NSData *iv = RandomBytes(16);
    NSData *ciphertext = AESCTR(plaintext, self.workKey, iv);
    if (!iv || !ciphertext) {
        [self fail:[NSString stringWithFormat:@"encryption failed for %@", label] code:6];
        return;
    }
    NSMutableData *payload = [NSMutableData dataWithData:iv];
    [payload appendData:ciphertext];
    [self sendPayload:payload head:0xDC characteristic:characteristic label:label];
}

- (NSData *)decryptEnvelope:(NSData *)payload {
    if (payload.length <= 16 || self.workKey.length != 16) return nil;
    NSData *iv = [payload subdataWithRange:NSMakeRange(0, 16)];
    NSData *ciphertext = [payload subdataWithRange:NSMakeRange(16, payload.length - 16)];
    return AESCTR(ciphertext, self.workKey, iv);
}

- (void)sendLocalBindRequest {
    if (self.bindSent || !self.bankInfo) {
        if (!self.bankInfo) {
            [self emit:@"bind_unavailable" values:@{}];
            [self sendUserProfile];
        }
        return;
    }
    self.bindSent = YES;
    NSMutableData *bind = [NSMutableData dataWithLength:30];
    ((uint8_t *)bind.mutableBytes)[0] = '0';
    [self emit:@"local_bind_start" values:@{
        @"huid": @"offline-0",
        @"cloud_account": @NO,
        @"instruction": @"请站上秤完成本地绑定"
    }];
    [self sendEncryptedPlaintext:bind characteristic:self.bankInfo label:@"local_bind"];
}

- (void)sendUserProfile {
    if (![self hasCompleteProfile] || !self.userInfo) return;
    // Advanced models accept the 70-byte variant. Byte 69 is the optional
    // month component used for age precision; zero is the official "unknown"
    // value when only a birth year is available.
    NSMutableData *profile = [NSMutableData dataWithLength:70];
    uint8_t *bytes = profile.mutableBytes;

    // Bytes 0...29 and 30...61 are Huawei/account identifiers. The official
    // offline path uses ASCII "0" as the local HUID and zero-pads the rest.
    bytes[0] = '0';
    bytes[62] = (uint8_t)self.profileSex;
    bytes[63] = (uint8_t)self.profileAge;
    uint16_t height = (uint16_t)self.profileHeightCM;
    bytes[64] = (uint8_t)(height & 0xFF);
    bytes[65] = (uint8_t)(height >> 8);
    uint16_t weight = (uint16_t)llround(self.profileWeightKG * 100.0);
    bytes[66] = (uint8_t)(weight & 0xFF);
    bytes[67] = (uint8_t)(weight >> 8);
    bytes[68] = 0; // main/local user, not a guest measurement
    bytes[69] = 0; // birthday month offset unknown

    [self emit:@"profile_prepared" values:@{
        @"sex": self.profileSex == 1 ? @"male" : @"female",
        @"age": @(self.profileAge),
        @"height_cm": @(self.profileHeightCM),
        @"weight_kg": @(self.profileWeightKG),
        @"cloud_account": @NO
    }];
    [self sendEncryptedPlaintext:profile characteristic:self.userInfo label:@"set_user_profile"];
}

- (void)beginMeasurement {
    if (self.startSent) return;
    self.startSent = YES;
    [self sendPayload:[NSData data] head:0xDB characteristic:self.startMeasure label:@"start_measure"];
    self.heartbeatTimer = [NSTimer scheduledTimerWithTimeInterval:3.0
                                                          target:self
                                                        selector:@selector(sendHeartbeat:)
                                                        userInfo:nil
                                                         repeats:YES];
    [self emit:@"ready" values:@{@"instruction": @"请赤脚站上体脂秤并保持不动"}];
}

- (void)sendHeartbeat:(NSTimer *)timer {
    if (self.scale.state != CBPeripheralStateConnected || !self.heartbeat) return;
    [self sendPayload:[NSData data] head:0xDB characteristic:self.heartbeat label:@"heartbeat"];
}

- (void)handleEncryptedMeasurement:(NSData *)payload
                    characteristic:(CBCharacteristic *)characteristic {
    if (payload.length <= 16 || self.workKey.length != 16) {
        [self emit:@"encrypted_payload_invalid" values:@{@"hex": Hex(payload)}];
        return;
    }
    NSData *plain = [self decryptEnvelope:payload];
    if (!plain) {
        [self emit:@"decrypt_failed" values:@{@"hex": Hex(payload)}];
        return;
    }

    NSMutableDictionary *result = [NSMutableDictionary dictionaryWithDictionary:@{
        @"uuid": characteristic.UUID.UUIDString,
        @"raw": Hex(plain),
        @"bytes": @(plain.length)
    }];
    const uint8_t *bytes = plain.bytes;
    if (plain.length >= 13 && bytes[0] == 0xA8) {
        uint16_t year = (uint16_t)(bytes[4] | (bytes[5] << 8));
        result[@"timestamp"] = [NSString stringWithFormat:@"%04u-%02u-%02uT%02u:%02u:%02u",
                                year, bytes[6], bytes[7], bytes[8], bytes[9], bytes[10]];
        uint16_t rawWeight = (uint16_t)(bytes[11] | (bytes[12] << 8));
        result[@"weight_kg"] = @((double)rawWeight / 1000.0);
        if (plain.length >= 26) {
            uint16_t heartRate = (uint16_t)(bytes[24] | (bytes[25] << 8));
            if (heartRate > 0 && heartRate < 250) result[@"heart_rate_bpm"] = @(heartRate);
        }
    } else if (plain.length >= 14) {
        uint16_t rawWeight = (uint16_t)(bytes[0] | (bytes[1] << 8));
        uint16_t rawFatRate = (uint16_t)(bytes[2] | (bytes[3] << 8));
        double measuredWeightKG = (double)rawWeight / 100.0;
        result[@"weight_kg"] = @(measuredWeightKG);
        result[@"scale_body_fat_raw_tenths_percent"] = @(rawFatRate);
        if (rawFatRate > 0) {
            result[@"scale_body_fat_percent"] = @((double)rawFatRate / 10.0);
        }
        uint16_t year = (uint16_t)(bytes[4] | (bytes[5] << 8));
        result[@"timestamp"] = [NSString stringWithFormat:@"%04u-%02u-%02uT%02u:%02u:%02u",
                                year, bytes[6], bytes[7], bytes[8], bytes[9], bytes[10]];
        result[@"timezone_raw"] = @(bytes[11]);

        if (plain.length >= 38) {
            NSArray<NSNumber *> *low = SixUInt16(bytes, 12);
            NSArray<NSNumber *> *high = SixUInt16(bytes, 26);
            result[@"low_frequency_impedance_raw"] = low;
            result[@"low_frequency_impedance_ohm"] = NamedImpedance(low);
            result[@"low_frequency_segments"] = SegmentResistance(low);
            result[@"high_frequency_impedance_raw"] = high;
            result[@"high_frequency_impedance_ohm"] = NamedImpedance(high);
            result[@"high_frequency_segments"] = SegmentResistance(high);

            uint16_t heartRate = (uint16_t)(bytes[24] | (bytes[25] << 8));
            result[@"heart_rate_raw_bpm"] = @(heartRate);
            if (heartRate > 0 && heartRate < 250) {
                result[@"heart_rate_bpm"] = @(heartRate);
            }
            result[@"packet_type"] = @"dual_frequency_eight_electrode";
        } else {
            NSMutableArray<NSNumber *> *channels = [NSMutableArray array];
            for (NSUInteger offset = 12; offset + 1 < plain.length; offset += 2) {
                uint16_t value = (uint16_t)(bytes[offset] | (bytes[offset + 1] << 8));
                [channels addObject:@(value)];
            }
            result[@"unclassified_channels"] = channels;
            result[@"packet_type"] = @"short_or_legacy";
        }

        if ([self hasCompleteProfile]) {
            double calculationWeightKG =
                measuredWeightKG >= 30.0 ? measuredWeightKG : self.profileWeightKG;
            double heightM = (double)self.profileHeightCM / 100.0;
            double bmi = calculationWeightKG / (heightM * heightM);
            double estimatedFatPercent =
                1.20 * bmi + 0.23 * self.profileAge -
                10.8 * self.profileSex - 5.4;
            result[@"transparent_anthropometric_estimate"] = @{
                @"algorithm": @"Deurenberg_1991_BMI_age_sex",
                @"body_fat_percent": @(estimatedFatPercent),
                @"published_standard_error_percentage_points": @4.1,
                @"bmi": @(bmi),
                @"weight_kg_used": @(calculationWeightKG),
                @"uses_impedance": @NO
            };
            result[@"measured_weight_plausible"] =
                @(measuredWeightKG >= 30.0 && measuredWeightKG <= 300.0);
        }
    }
    self.measurementCount += 1;
    [self emit:@"measurement" values:result];

    // A background collector needs one complete body-composition packet per
    // weighing. Short/legacy packets and transient low-weight packets are
    // deliberately left to the collector's quality gate and do not end the
    // session.
    BOOL completeBodyPacket = plain.length >= 38 &&
        [result[@"packet_type"] isEqualToString:@"dual_frequency_eight_electrode"];
    double measuredWeightKG = [result[@"weight_kg"] doubleValue];
    double fatPercent = [result[@"scale_body_fat_percent"] doubleValue];
    BOOL profilePlausible = ![self hasCompleteProfile] ||
        fabs(measuredWeightKG - self.profileWeightKG) <= 20.0;
    if (self.exitAfterMeasurement && completeBodyPacket &&
        measuredWeightKG >= 30.0 && measuredWeightKG <= 300.0 &&
        fatPercent >= 2.0 && fatPercent <= 60.0 && profilePlausible) {
        [self.heartbeatTimer invalidate];
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 250 * NSEC_PER_MSEC),
                       dispatch_get_main_queue(), ^{
            if (self.scale) [self.central cancelPeripheralConnection:self.scale];
            exit(0);
        });
    }
}

- (void)handleStandardWeight:(NSData *)data {
    const uint8_t *bytes = data.bytes;
    if (data.length < 3) {
        [self emit:@"weight_raw" values:@{@"hex": Hex(data)}];
        return;
    }
    uint8_t flags = bytes[0];
    uint16_t rawWeight = (uint16_t)(bytes[1] | (bytes[2] << 8));
    BOOL imperial = (flags & 0x01) != 0;
    double value = rawWeight * (imperial ? 0.01 : 0.005);
    NSMutableDictionary *result = [NSMutableDictionary dictionaryWithDictionary:@{
        imperial ? @"weight_lb" : @"weight_kg": @(value),
        @"raw": Hex(data),
        @"stable": @YES
    }];
    NSUInteger offset = 3;
    if ((flags & 0x02) && data.length >= offset + 7) {
        uint16_t year = (uint16_t)(bytes[offset] | (bytes[offset + 1] << 8));
        result[@"timestamp"] = [NSString stringWithFormat:@"%04u-%02u-%02uT%02u:%02u:%02u",
                                year, bytes[offset + 2], bytes[offset + 3],
                                bytes[offset + 4], bytes[offset + 5], bytes[offset + 6]];
    }
    self.measurementCount += 1;
    [self emit:@"weight" values:result];
}

@end

static void PrintUsage(void) {
    fprintf(stderr,
            "Huawei Scale 3 Pro macOS connector\n"
            "Usage: huawei-scale [--mac MAC] [--name NAME] [--timeout SECONDS] [--measure-only]\n"
            "                    [--exit-after-measurement]\n"
            "                    [--sex male|female --birth-year YYYY --height CM --weight KG]\n"
            "       huawei-scale --self-test\n");
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSString *name = kDefaultScaleName;
        NSString *mac = kDefaultScaleMAC;
        NSTimeInterval timeout = 180;
        BOOL selfTest = NO;
        BOOL measureOnly = NO;
        BOOL exitAfterMeasurement = NO;
        NSInteger profileSex = -1;
        NSInteger birthYear = 0;
        NSInteger profileHeight = 0;
        double profileWeight = 0;

        for (int i = 1; i < argc; i++) {
            NSString *argument = [NSString stringWithUTF8String:argv[i]];
            if ([argument isEqualToString:@"--self-test"]) {
                selfTest = YES;
            } else if ([argument isEqualToString:@"--measure-only"]) {
                measureOnly = YES;
            } else if ([argument isEqualToString:@"--exit-after-measurement"]) {
                exitAfterMeasurement = YES;
            } else if ([argument isEqualToString:@"--mac"] && i + 1 < argc) {
                mac = [NSString stringWithUTF8String:argv[++i]];
            } else if ([argument isEqualToString:@"--name"] && i + 1 < argc) {
                name = [NSString stringWithUTF8String:argv[++i]];
            } else if ([argument isEqualToString:@"--timeout"] && i + 1 < argc) {
                timeout = MAX(10, atof(argv[++i]));
            } else if ([argument isEqualToString:@"--sex"] && i + 1 < argc) {
                NSString *sex = [[NSString stringWithUTF8String:argv[++i]] lowercaseString];
                if ([sex isEqualToString:@"male"] || [sex isEqualToString:@"男"]) profileSex = 1;
                else if ([sex isEqualToString:@"female"] || [sex isEqualToString:@"女"]) profileSex = 0;
                else {
                    fprintf(stderr, "--sex must be male/female or 男/女\n");
                    return 1;
                }
            } else if ([argument isEqualToString:@"--birth-year"] && i + 1 < argc) {
                birthYear = atoi(argv[++i]);
            } else if ([argument isEqualToString:@"--height"] && i + 1 < argc) {
                profileHeight = atoi(argv[++i]);
            } else if ([argument isEqualToString:@"--weight"] && i + 1 < argc) {
                profileWeight = atof(argv[++i]);
            } else if ([argument isEqualToString:@"--help"] ||
                       [argument isEqualToString:@"-h"]) {
                PrintUsage();
                return 0;
            } else {
                PrintUsage();
                return 1;
            }
        }

        if (selfTest) return RunSelfTest() ? 0 : 1;
        if (mac.length == 0 || !RootKeyForMAC(mac)) {
            fprintf(stderr, "A valid Bluetooth MAC is required via --mac\n");
            return 1;
        }
        NSInteger currentYear = [[NSCalendar currentCalendar]
            component:NSCalendarUnitYear fromDate:[NSDate date]];
        NSInteger profileAge = birthYear > 0 ? currentYear - birthYear : 0;
        BOOL anyProfileValue = profileSex >= 0 || birthYear > 0 ||
                               profileHeight > 0 || profileWeight > 0;
        BOOL completeProfile = profileSex >= 0 && profileAge >= 5 && profileAge <= 120 &&
                               profileHeight >= 80 && profileHeight <= 250 &&
                               profileWeight >= 10.0 && profileWeight <= 300.0;
        if (anyProfileValue && !completeProfile) {
            fprintf(stderr, "Profile requires valid --sex, --birth-year, --height and --weight\n");
            return 1;
        }

        __unused HuaweiScaleConnector *connector =
            [[HuaweiScaleConnector alloc] initWithName:name
                                                   mac:mac
                                               timeout:timeout
                                           measureOnly:measureOnly
                                  exitAfterMeasurement:exitAfterMeasurement
                                            profileSex:profileSex
                                                   age:profileAge
                                              heightCM:profileHeight
                                              weightKG:profileWeight];
        [[NSRunLoop mainRunLoop] run];
    }
    return 0;
}
