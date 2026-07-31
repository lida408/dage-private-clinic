import AppKit
import Darwin
import Foundation
import UserNotifications

private struct ScaleSnapshot: Decodable {
    let total: Int
    let accepted: Int?
    let pending: Int?
    let synced: Int?
    let modelRuntimeReady: Bool?
    let notionDirectConfigured: Bool?
    let notionDetailURL: String?
    let notionDailyURL: String?
    let lastSyncError: String?
    let dietAnalytics: DietAnalytics?
    let latestAttempt: MeasurementAttempt?
    let latest: LatestMeasurement?

    private enum CodingKeys: String, CodingKey {
        case total, accepted, pending, synced, latest
        case modelRuntimeReady = "model_runtime_ready"
        case notionDirectConfigured = "notion_direct_configured"
        case notionDetailURL = "notion_detail_url"
        case notionDailyURL = "notion_daily_url"
        case lastSyncError = "last_sync_error"
        case dietAnalytics = "diet_analytics"
        case latestAttempt = "latest_attempt"
    }
}

private struct MeasurementAttempt: Decodable {
    let id: String
    let measuredAt: String
    let accepted: Bool
    let quality: String
    let reasons: [String]

    private enum CodingKeys: String, CodingKey {
        case id, accepted, quality, reasons
        case measuredAt = "measured_at"
    }
}

private struct DietAnalytics: Decodable {
    let version: String?
    let generatedAt: String?
    let dayCount: Int
    let finalizedDayCount: Int
    let duplicatePageCount: Int
    let baselineStatus: String
    let latest: DietLatest?
    let recentRecords: [DietRecordPreview]?
    let rolling: DietRolling?
    let bodyPairing: DietBodyPairing?
    let notes: [String]?
    let disclaimer: String?

    private enum CodingKeys: String, CodingKey {
        case version, latest, rolling, notes, disclaimer
        case generatedAt = "generated_at"
        case dayCount = "day_count"
        case finalizedDayCount = "finalized_day_count"
        case duplicatePageCount = "duplicate_page_count"
        case baselineStatus = "baseline_status"
        case recentRecords = "recent_records"
        case bodyPairing = "body_pairing"
    }
}

private struct DietLatest: Decodable {
    let date: String
    let isFinalized: Bool
    let recordCompleteness: Double?
    let mealCount: Int?
    let caloriesLow: Double?
    let caloriesHigh: Double?
    let caloriesMid: Double?
    let proteinLow: Double?
    let proteinHigh: Double?
    let proteinMid: Double?
    let proteinPerKg: Double?
    let breakfast: String?
    let lunch: String?
    let dinner: String?
    let snack: String?
    let training: String?
    let trainingLogged: Bool?
    let sleepLogged: Bool?

    private enum CodingKeys: String, CodingKey {
        case date
        case isFinalized = "is_finalized"
        case recordCompleteness = "record_completeness"
        case mealCount = "meal_count"
        case caloriesLow = "calories_low"
        case caloriesHigh = "calories_high"
        case caloriesMid = "calories_mid_kcal"
        case proteinLow = "protein_low_g"
        case proteinHigh = "protein_high_g"
        case proteinMid = "protein_mid_g"
        case proteinPerKg = "protein_g_per_kg"
        case breakfast, lunch, dinner, snack, training
        case trainingLogged = "training_logged"
        case sleepLogged = "sleep_logged"
    }
}

private struct DietRecordPreview: Decodable {
    let date: String
    let isFinalized: Bool
    let mealCount: Int
    let caloriesMid: Double?
    let proteinMid: Double?
    let breakfast: String?
    let lunch: String?
    let dinner: String?
    let snack: String?
    let training: String?
    let trainingLogged: Bool?
    let sleepLogged: Bool?

    private enum CodingKeys: String, CodingKey {
        case date, breakfast, lunch, dinner, snack, training
        case isFinalized = "is_finalized"
        case mealCount = "meal_count"
        case caloriesMid = "calories_mid_kcal"
        case proteinMid = "protein_mid_g"
        case trainingLogged = "training_logged"
        case sleepLogged = "sleep_logged"
    }
}

private struct DietRolling: Decodable {
    let sevenDay: DietRollingWindow?
    let fourteenDay: DietRollingWindow?

    private enum CodingKeys: String, CodingKey {
        case sevenDay = "seven_day"
        case fourteenDay = "fourteen_day"
    }
}

private struct DietRollingWindow: Decodable {
    let validDays: Int
    let recordedDays: Int?
    let trainingDays: Int?
    let caloriesMid: Double?
    let proteinMid: Double?
    let proteinPerKg: Double?

    private enum CodingKeys: String, CodingKey {
        case validDays = "valid_days"
        case recordedDays = "recorded_days"
        case trainingDays = "training_days"
        case caloriesMid = "calories_mid_kcal"
        case proteinMid = "protein_mid_g"
        case proteinPerKg = "protein_g_per_kg"
    }
}

private struct DietBodyPairing: Decodable {
    let sameDayCount: Int
    let lagPairCount: Int
    let status: String
    let calorieCorrelation: Double?
    let proteinCorrelation: Double?
    let explanation: String

    private enum CodingKeys: String, CodingKey {
        case status, explanation
        case sameDayCount = "same_day_count"
        case lagPairCount = "lag_pair_count"
        case calorieCorrelation = "calorie_to_next_weight_correlation"
        case proteinCorrelation = "protein_to_next_ffm_correlation"
    }
}

private struct LatestMeasurement: Decodable {
    let id: String
    let title: String
    let measuredAt: String
    let weightKg: Double
    let scaleBodyFatPercent: Double?
    let fatMassKg: Double?
    let fatFreeMassKg: Double?
    let heartRateBpm: Int?
    let lowWholeBodyOhm: Double?
    let highWholeBodyOhm: Double?
    let quality: String
    let lowFrequencyImpedanceOhm: [String: Double]?
    let highFrequencyImpedanceOhm: [String: Double]?
    let lowFrequencySegments: [String: Double]?
    let highFrequencySegments: [String: Double]?
    let modelStatus: String?
    let vendorModel: VendorBodyComposition?
    let personalAnalytics: PersonalAnalytics?

    private enum CodingKeys: String, CodingKey {
        case id, title, quality
        case measuredAt = "measured_at"
        case weightKg = "weight_kg"
        case scaleBodyFatPercent = "scale_body_fat_percent"
        case fatMassKg = "fat_mass_kg"
        case fatFreeMassKg = "fat_free_mass_kg"
        case heartRateBpm = "heart_rate_bpm"
        case lowWholeBodyOhm = "low_whole_body_ohm"
        case highWholeBodyOhm = "high_whole_body_ohm"
        case lowFrequencyImpedanceOhm = "low_frequency_impedance_ohm"
        case highFrequencyImpedanceOhm = "high_frequency_impedance_ohm"
        case lowFrequencySegments = "low_frequency_segments"
        case highFrequencySegments = "high_frequency_segments"
        case modelStatus = "model_status"
        case vendorModel = "vendor_model"
        case personalAnalytics = "personal_analytics"
    }
}

private struct VendorBodyComposition: Decodable {
    let version: String?
    let explanation: String?
    let bodyTypeLabel: String?
    let bodyShapeLabel: String?
    let metrics: VendorMetrics
    let flags: VendorFlags

    private enum CodingKeys: String, CodingKey {
        case version, explanation, metrics, flags
        case bodyTypeLabel = "body_type_label"
        case bodyShapeLabel = "body_shape_label"
    }
}

private struct VendorMetrics: Decodable {
    let bmi: Double?
    let fatFreeMassKg: Double?
    let fatMassKg: Double?
    let bodyFatPercent: Double?
    let muscleMassKg: Double?
    let skeletalMuscleMassKg: Double?
    let totalBodyWaterPercent: Double?
    let totalBodyWaterMassKg: Double?
    let proteinPercent: Double?
    let proteinMassKg: Double?
    let boneMassKg: Double?
    let visceralFat: Double?
    let waistHipRatio: Double?
    let skeletalMuscleIndex: Double?
    let leftArmMuscleKg: Double?
    let rightArmMuscleKg: Double?
    let leftLegMuscleKg: Double?
    let rightLegMuscleKg: Double?
    let trunkMuscleKg: Double?
    let leftArmFatKg: Double?
    let rightArmFatKg: Double?
    let leftLegFatKg: Double?
    let rightLegFatKg: Double?
    let trunkFatKg: Double?

    private enum CodingKeys: String, CodingKey {
        case bmi
        case fatFreeMassKg = "fat_free_mass_kg"
        case fatMassKg = "fat_mass_kg"
        case bodyFatPercent = "body_fat_percent"
        case muscleMassKg = "muscle_mass_kg"
        case skeletalMuscleMassKg = "skeletal_muscle_mass_kg"
        case totalBodyWaterPercent = "total_body_water_percent"
        case totalBodyWaterMassKg = "total_body_water_mass_kg"
        case proteinPercent = "protein_percent"
        case proteinMassKg = "protein_mass_kg"
        case boneMassKg = "bone_or_inorganic_salt_mass_kg"
        case visceralFat = "visceral_fat"
        case waistHipRatio = "waist_hip_ratio"
        case skeletalMuscleIndex = "skeletal_muscle_index_kg_m2"
        case leftArmMuscleKg = "left_arm_muscle_mass_kg"
        case rightArmMuscleKg = "right_arm_muscle_mass_kg"
        case leftLegMuscleKg = "left_leg_muscle_mass_kg"
        case rightLegMuscleKg = "right_leg_muscle_mass_kg"
        case trunkMuscleKg = "trunk_muscle_mass_kg"
        case leftArmFatKg = "left_arm_fat_mass_kg"
        case rightArmFatKg = "right_arm_fat_mass_kg"
        case leftLegFatKg = "left_leg_fat_mass_kg"
        case rightLegFatKg = "right_leg_fat_mass_kg"
        case trunkFatKg = "trunk_fat_mass_kg"
    }
}

private struct VendorFlags: Decodable {
    let basalMetabolicRate: Int?
    let visceralFatDisplayLevel: Int?
    let score: Int?
    let bodyAge: Int?

    private enum CodingKeys: String, CodingKey {
        case basalMetabolicRate = "basal_metabolic_rate_kcal"
        case visceralFatDisplayLevel = "visceral_fat_display_level"
        case score
        case bodyAge = "body_age"
    }
}

private struct PersonalAnalytics: Decodable {
    let version: String
    let quality: AnalyticsQuality
    let structure: AnalyticsStructure
    let balance: AnalyticsBalance
    let trend: AnalyticsTrend
    let hydration: AnalyticsHydration
    let recomposition: AnalyticsStatus
    let recovery: AnalyticsRecovery
    let fingerprint: AnalyticsFingerprint
    let changeExplanation: String
    let alerts: [String]

    private enum CodingKeys: String, CodingKey {
        case version, quality, structure, balance, trend, hydration
        case recomposition, recovery, fingerprint, alerts
        case changeExplanation = "change_explanation"
    }
}

private struct AnalyticsQuality: Decodable {
    let score: Double?
    let label: String?
    let notes: [String]?
    let physiologyLimit: String?

    private enum CodingKeys: String, CodingKey {
        case score, label, notes
        case physiologyLimit = "physiology_limit"
    }
}

private struct AnalyticsStructure: Decodable {
    let fmi: Double?
    let ffmi: Double?
    let asmi: Double?
    let fatToSkeletalMuscleRatio: Double?
    let trunkToLimbFatRatio: Double?
    let targetWeights: [String: Double]?
    let targetNote: String?

    private enum CodingKeys: String, CodingKey {
        case fmi = "fmi_kg_m2"
        case ffmi = "ffmi_kg_m2"
        case asmi = "asmi_kg_m2"
        case fatToSkeletalMuscleRatio = "fat_to_skeletal_muscle_ratio"
        case trunkToLimbFatRatio = "trunk_to_limb_fat_ratio"
        case targetWeights = "target_weight_kg_by_body_fat_percent"
        case targetNote = "target_note"
    }
}

private struct AnalyticsBalance: Decodable {
    let lowArmImpedancePercent: Double?
    let highArmImpedancePercent: Double?
    let lowLegImpedancePercent: Double?
    let highLegImpedancePercent: Double?
    let armMusclePercent: Double?
    let legMusclePercent: Double?
    let armFatPercent: Double?
    let legFatPercent: Double?
    let status: String
    let directionNote: String?
    let clinicalLimit: String?

    private enum CodingKeys: String, CodingKey {
        case status
        case lowArmImpedancePercent = "low_arm_impedance_percent"
        case highArmImpedancePercent = "high_arm_impedance_percent"
        case lowLegImpedancePercent = "low_leg_impedance_percent"
        case highLegImpedancePercent = "high_leg_impedance_percent"
        case armMusclePercent = "arm_muscle_percent"
        case legMusclePercent = "leg_muscle_percent"
        case armFatPercent = "arm_fat_percent"
        case legFatPercent = "leg_fat_percent"
        case directionNote = "direction_note"
        case clinicalLimit = "clinical_limit"
    }
}

private struct AnalyticsTrend: Decodable {
    let measurementCount: Int
    let dayCount: Int
    let spanDays: Double
    let baselineStatus: String
    let confidence: String
    let trustedWeightKg: Double?
    let weightChangeRecentKg: Double?
    let weightSlopeKgWeek: Double?
    let bodyFatSlopePPWeek: Double?
    let fatMassSlopeKgWeek: Double?
    let fatFreeMassSlopeKgWeek: Double?
    let skeletalMuscleSlopeKgWeek: Double?

    private enum CodingKeys: String, CodingKey {
        case confidence
        case measurementCount = "measurement_count"
        case dayCount = "day_count"
        case spanDays = "span_days"
        case baselineStatus = "baseline_status"
        case trustedWeightKg = "trusted_weight_kg"
        case weightChangeRecentKg = "weight_change_recent_kg"
        case weightSlopeKgWeek = "weight_slope_kg_week"
        case bodyFatSlopePPWeek = "body_fat_slope_pp_week"
        case fatMassSlopeKgWeek = "fat_mass_slope_kg_week"
        case fatFreeMassSlopeKgWeek = "fat_free_mass_slope_kg_week"
        case skeletalMuscleSlopeKgWeek = "skeletal_muscle_slope_kg_week"
    }
}

private struct AnalyticsHydration: Decodable {
    let dualFrequencyRatio: Double?
    let baselineRatio: Double?
    let relativePercent: Double?
    let disturbanceScore: Double?
    let status: String
    let confidence: String
    let note: String?

    private enum CodingKeys: String, CodingKey {
        case status, confidence, note
        case dualFrequencyRatio = "dual_frequency_ratio"
        case baselineRatio = "baseline_ratio"
        case relativePercent = "relative_percent"
        case disturbanceScore = "disturbance_score"
    }
}

private struct AnalyticsStatus: Decodable {
    let status: String
    let confidence: String
    let note: String?
}

private struct AnalyticsRecovery: Decodable {
    let score: Double?
    let status: String
    let confidence: String
    let heartRateBaseline: Double?
    let heartRateRobustZ: Double?
    let note: String?

    private enum CodingKeys: String, CodingKey {
        case score, status, confidence, note
        case heartRateBaseline = "heart_rate_baseline_bpm"
        case heartRateRobustZ = "heart_rate_robust_z"
    }
}

private struct AnalyticsFingerprint: Decodable {
    let similarityScore: Double?
    let status: String
    let confidence: String
    let note: String?

    private enum CodingKeys: String, CodingKey {
        case status, confidence, note
        case similarityScore = "similarity_score"
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate,
                         UNUserNotificationCenterDelegate {
    private let installDirectory =
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/BodyScaleAgent")
    private let collectorLaunchAgentLabel = "com.loopengine.body-scale-agent"
    private var notionURL: URL?
    private var notionDailyURL: URL?

    private var statusItem: NSStatusItem!
    private let menu = NSMenu()
    private let collectorItem = NSMenuItem(title: "采集状态：正在启动", action: nil, keyEquivalent: "")
    private let measurementAttemptItem = NSMenuItem(
        title: "刚才测量：正在检查",
        action: nil,
        keyEquivalent: ""
    )
    private let measuredAtItem = NSMenuItem(title: "最近有效测量：暂无", action: nil, keyEquivalent: "")
    private let bodyOverviewItem = NSMenuItem(title: "身体：暂无测量", action: nil, keyEquivalent: "")
    private let dietOverviewItem = NSMenuItem(title: "今日饮食：正在读取", action: nil, keyEquivalent: "")
    private let weightItem = NSMenuItem(title: "体重：—", action: nil, keyEquivalent: "")
    private let bodyFatItem = NSMenuItem(title: "秤体脂率：—", action: nil, keyEquivalent: "")
    private let fatMassItem = NSMenuItem(title: "脂肪量：—", action: nil, keyEquivalent: "")
    private let fatFreeMassItem = NSMenuItem(title: "去脂体重：—", action: nil, keyEquivalent: "")
    private let heartRateItem = NSMenuItem(title: "心率：—", action: nil, keyEquivalent: "")
    private let lowImpedanceItem = NSMenuItem(title: "低频全身阻抗：—", action: nil, keyEquivalent: "")
    private let highImpedanceItem = NSMenuItem(title: "高频全身阻抗：—", action: nil, keyEquivalent: "")
    private let syncItem = NSMenuItem(title: "Notion：正在检查", action: nil, keyEquivalent: "")
    private let measurementDetailMenu = NSMenu(title: "本次测量详情")
    private let pathDetailMenu = NSMenu(title: "八电极原始路径")
    private let segmentDetailMenu = NSMenu(title: "五段等效阻抗")
    private let modelOverallMenu = NSMenu(title: "设备模型整体指标")
    private let modelSegmentMenu = NSMenu(title: "设备模型躯段指标")
    private let trendMenu = NSMenu(title: "个人可信趋势")
    private let structureMenu = NSMenu(title: "结构指数与目标模拟")
    private let balanceMenu = NSMenu(title: "左右平衡分析")
    private let hydrationMenu = NSMenu(title: "水分与恢复信号")
    private let dietMenu = NSMenu(title: "饮食与训练")
    private let recentRecordsMenu = NSMenu(title: "近 7 日原始记录")
    private let dietTrendMenu = NSMenu(title: "7 / 14 日趋势")
    private let dietPairingMenu = NSMenu(title: "饮食与身体联动")
    private let qualityMenu = NSMenu(title: "测量可信度")
    private let accuracyMenu = NSMenu(title: "数值来源与准确性")
    private var timer: Timer?
    private var lastSeenMeasurementID: String?
    private var didLoadInitialSnapshot = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        ensureCollectorServiceRunning()
        configureStatusItem()
        configureMenu()
        configureNotifications()
        refresh()
        timer = Timer.scheduledTimer(
            timeInterval: 3,
            target: self,
            selector: #selector(refresh),
            userInfo: nil,
            repeats: true
        )
    }

    func applicationWillTerminate(_ notification: Notification) {
        timer?.invalidate()
    }

    private func configureStatusItem() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        guard let button = statusItem.button else { return }
        if let image = NSImage(
            systemSymbolName: "scalemass",
            accessibilityDescription: "体脂秤"
        ) {
            image.isTemplate = true
            button.image = image
            button.imagePosition = .imageLeft
        }
        button.title = " 等待测量"
        button.toolTip = "达哥的私人黑诊所：正在启动"
    }

    private func configureMenu() {
        menu.delegate = self
        let titleItem = NSMenuItem(
            title: "达哥的私人黑诊所",
            action: nil,
            keyEquivalent: ""
        )
        titleItem.isEnabled = false
        menu.addItem(titleItem)
        menu.addItem(collectorItem)
        menu.addItem(.separator())
        measurementAttemptItem.isHidden = true
        [measurementAttemptItem, measuredAtItem, bodyOverviewItem, dietOverviewItem]
            .forEach {
                $0.isEnabled = false
                menu.addItem($0)
            }
        [
            weightItem,
            bodyFatItem,
            fatMassItem,
            fatFreeMassItem,
            heartRateItem,
            lowImpedanceItem,
            highImpedanceItem,
        ].forEach {
            $0.isEnabled = false
            measurementDetailMenu.addItem($0)
        }
        menu.addItem(.separator())
        let dietItem = NSMenuItem(
            title: "今日饮食与训练",
            action: nil,
            keyEquivalent: ""
        )
        dietItem.submenu = dietMenu
        menu.addItem(dietItem)
        let trendItem = NSMenuItem(
            title: "个人可信趋势",
            action: nil,
            keyEquivalent: ""
        )
        trendItem.submenu = trendMenu
        menu.addItem(trendItem)
        let structureItem = NSMenuItem(
            title: "结构指数与目标模拟",
            action: nil,
            keyEquivalent: ""
        )
        structureItem.submenu = structureMenu
        menu.addItem(structureItem)
        let hydrationItem = NSMenuItem(
            title: "水分与恢复信号",
            action: nil,
            keyEquivalent: ""
        )
        hydrationItem.submenu = hydrationMenu
        menu.addItem(hydrationItem)
        let qualityItem = NSMenuItem(
            title: "测量可信度与提醒",
            action: nil,
            keyEquivalent: ""
        )
        qualityItem.submenu = qualityMenu
        menu.addItem(qualityItem)

        menu.addItem(.separator())
        let measurementDetailItem = NSMenuItem(
            title: "本次测量详情",
            action: nil,
            keyEquivalent: ""
        )
        measurementDetailItem.submenu = measurementDetailMenu
        menu.addItem(measurementDetailItem)
        let modelOverallItem = NSMenuItem(
            title: "体成分整体指标（模型估算）",
            action: nil,
            keyEquivalent: ""
        )
        modelOverallItem.submenu = modelOverallMenu
        menu.addItem(modelOverallItem)
        let modelSegmentItem = NSMenuItem(
            title: "躯段肌肉与脂肪（模型估算）",
            action: nil,
            keyEquivalent: ""
        )
        modelSegmentItem.submenu = modelSegmentMenu
        menu.addItem(modelSegmentItem)
        let balanceItem = NSMenuItem(
            title: "左右平衡分析",
            action: nil,
            keyEquivalent: ""
        )
        balanceItem.submenu = balanceMenu
        menu.addItem(balanceItem)

        menu.addItem(.separator())
        let segmentDetailItem = NSMenuItem(
            title: "五段等效阻抗与左右差异",
            action: nil,
            keyEquivalent: ""
        )
        segmentDetailItem.submenu = segmentDetailMenu
        menu.addItem(segmentDetailItem)
        let pathDetailItem = NSMenuItem(
            title: "八电极原始路径（12 路）",
            action: nil,
            keyEquivalent: ""
        )
        pathDetailItem.submenu = pathDetailMenu
        menu.addItem(pathDetailItem)
        let accuracyItem = NSMenuItem(
            title: "数值来源与准确性",
            action: nil,
            keyEquivalent: ""
        )
        accuracyItem.submenu = accuracyMenu
        menu.addItem(accuracyItem)
        configureAccuracyMenu()
        menu.addItem(.separator())
        syncItem.isEnabled = false
        menu.addItem(syncItem)
        menu.addItem(.separator())
        menu.addItem(
            withTitle: "打开 Notion 每日饮食与训练",
            action: #selector(openDailyNotion),
            keyEquivalent: ""
        ).target = self
        menu.addItem(
            withTitle: "打开 Notion 测量明细",
            action: #selector(openNotion),
            keyEquivalent: ""
        ).target = self
        menu.addItem(
            withTitle: "只读刷新饮食训练",
            action: #selector(refreshDietLocal),
            keyEquivalent: "d"
        ).target = self
        menu.addItem(
            withTitle: "同步测量并刷新饮食训练",
            action: #selector(syncNotionNow),
            keyEquivalent: "s"
        ).target = self
        menu.addItem(
            withTitle: "刷新当前显示",
            action: #selector(refresh),
            keyEquivalent: "r"
        ).target = self
        menu.addItem(.separator())
        menu.addItem(
            withTitle: "配置 Notion 组件直连…",
            action: #selector(setupNotionDirect),
            keyEquivalent: ""
        ).target = self
        menu.addItem(
            withTitle: "打开本地数据文件夹",
            action: #selector(openDataDirectory),
            keyEquivalent: ""
        ).target = self
        menu.addItem(.separator())
        menu.addItem(
            withTitle: "退出达哥的私人黑诊所",
            action: #selector(quitApplication),
            keyEquivalent: "q"
        ).target = self
        statusItem.menu = menu
    }

    private func configureNotifications() {
        let center = UNUserNotificationCenter.current()
        center.delegate = self
        center.requestAuthorization(options: [.alert, .sound]) { _, _ in }
    }

    func menuWillOpen(_ menu: NSMenu) {
        refresh()
    }

    @objc private func refresh() {
        let collectorState = readCollectorState()
        collectorItem.title = "采集状态：\(collectorState)"
        statusItem.button?.toolTip = "达哥的私人黑诊所：\(collectorState)"

        guard let snapshot = readSnapshot() else {
            updateStatusBarTitle(latest: nil, collectorState: collectorState)
            syncItem.title = "Notion：本地数据未就绪"
            updateDietMenu(nil)
            return
        }
        apply(snapshot, collectorState: collectorState)
    }

    private func apply(_ snapshot: ScaleSnapshot, collectorState: String) {
        notionURL = snapshot.notionDetailURL.flatMap(URL.init(string:))
        notionDailyURL = snapshot.notionDailyURL.flatMap(URL.init(string:))
        updateDietMenu(snapshot.dietAnalytics)
        updateMeasurementAttempt(snapshot.latestAttempt)
        guard let latest = snapshot.latest else {
            updateStatusBarTitle(latest: nil, collectorState: collectorState)
            measuredAtItem.title = "最近有效测量：暂无"
            bodyOverviewItem.title = "身体：暂无测量"
            syncItem.title = "Notion：暂无待同步记录"
            didLoadInitialSnapshot = true
            return
        }

        let fatTitle = latest.scaleBodyFatPercent.map { String(format: "%.1f%%", $0) } ?? "—"
        updateStatusBarTitle(latest: latest, collectorState: collectorState)
        measuredAtItem.title = "最近有效测量：\(formatDate(latest.measuredAt))"
        let fatOverview = latest.scaleBodyFatPercent.map {
            String(format: "%.1f%%", $0)
        } ?? "—"
        let fatFreeOverview = latest.fatFreeMassKg.map {
            String(format: "%.2f kg", $0)
        } ?? "—"
        bodyOverviewItem.title = String(
            format: "身体：%.2f kg · 体脂 %@ · 去脂 %@",
            latest.weightKg,
            fatOverview,
            fatFreeOverview
        )
        weightItem.title = String(format: "体重：%.2f kg", latest.weightKg)
        bodyFatItem.title = "秤体脂率：\(fatTitle)"
        fatMassItem.title = formatted("脂肪量", latest.fatMassKg, "kg", digits: 2)
        fatFreeMassItem.title = formatted("去脂体重", latest.fatFreeMassKg, "kg", digits: 2)
        heartRateItem.title = latest.heartRateBpm.map {
            "心率：\($0) bpm"
        } ?? "心率：未测出"
        lowImpedanceItem.title =
            formatted("低频全身阻抗", latest.lowWholeBodyOhm, "Ω", digits: 2)
        highImpedanceItem.title =
            formatted("高频全身阻抗", latest.highWholeBodyOhm, "Ω", digits: 2)
        updateImpedanceMenus(latest)
        updateModelMenus(latest)
        updatePersonalAnalyticsMenus(latest)

        let pending = snapshot.pending ?? 0
        if snapshot.notionDirectConfigured != true {
            syncItem.title = "Notion：组件直连待配置"
        } else if snapshot.lastSyncError != nil && pending > 0 {
            syncItem.title = "Notion：直连失败，保留待重试（\(pending) 条）"
        } else if pending > 0 {
            syncItem.title = "Notion：组件直连待同步（\(pending) 条）"
        } else {
            syncItem.title = "Notion：组件直连已同步"
        }

        if didLoadInitialSnapshot,
           let previous = lastSeenMeasurementID,
           previous != latest.id {
            showMeasurementNotification(latest)
        }
        lastSeenMeasurementID = latest.id
        didLoadInitialSnapshot = true
    }

    private func updateMeasurementAttempt(_ attempt: MeasurementAttempt?) {
        guard let attempt, !attempt.accepted else {
            measurementAttemptItem.isHidden = true
            return
        }
        measurementAttemptItem.title =
            "刚才测量未通过（\(formatDate(attempt.measuredAt))）：\(measurementFailureMessage(attempt.reasons))"
        measurementAttemptItem.isHidden = false
    }

    private func measurementFailureMessage(_ reasons: [String]) -> String {
        let reasonSet = Set(reasons)
        if !reasonSet.isDisjoint(
            with: [
                "body_fat_missing_or_implausible",
                "low_frequency_impedance_implausible",
                "high_frequency_impedance_implausible",
            ]
        ) {
            return "手脚电极接触不完整"
        }
        if !reasonSet.isDisjoint(
            with: [
                "not_complete_dual_frequency_packet",
                "unexpected_packet_length",
                "missing_impedance_channels",
            ]
        ) {
            return "未完成八电极测量"
        }
        if !reasonSet.isDisjoint(
            with: [
                "weight_out_of_human_range",
                "weight_far_from_recent_profile",
            ]
        ) {
            return "重量信号异常"
        }
        if reasonSet.contains("missing_measurement_timestamp") {
            return "测量时间异常"
        }
        return "数据未通过质量校验"
    }

    private func updateDietMenu(_ analytics: DietAnalytics?) {
        dietMenu.removeAllItems()
        recentRecordsMenu.removeAllItems()
        dietTrendMenu.removeAllItems()
        dietPairingMenu.removeAllItems()
        guard let analytics else {
            dietOverviewItem.title = "今日饮食：尚未读取"
            addReadOnlyItem("尚未读取每日饮食与训练记录", to: dietMenu)
            addReadOnlyItem("可在主菜单选择“只读刷新饮食训练”", to: dietMenu)
            return
        }

        updateDietOverviewItems(analytics)

        if let latest = analytics.latest {
            addReadOnlyItem(
                "\(formatDietDate(latest.date))：\(latest.isFinalized ? "记录完整，已纳入趋势" : "记录进行中，暂不纳入趋势")",
                to: dietMenu
            )
            addRecordText("早餐", latest.breakfast, to: dietMenu)
            addRecordText("午餐", latest.lunch, to: dietMenu)
            addRecordText("晚餐", latest.dinner, to: dietMenu)
            addRecordText("加餐", latest.snack, to: dietMenu)
            if let training = latest.training {
                addRecordText("客观训练", training, to: dietMenu)
            }
            addReadOnlyItem(
                "睡眠：\(latest.sleepLogged == true ? "已记录" : "未记录")",
                to: dietMenu
            )
            dietMenu.addItem(.separator())
            addReadOnlyItem(
                dietRangeTitle(
                    "热量估算",
                    low: latest.caloriesLow,
                    high: latest.caloriesHigh,
                    midpoint: latest.caloriesMid,
                    unit: "kcal"
                ),
                to: dietMenu
            )
            addReadOnlyItem(
                dietRangeTitle(
                    "蛋白质估算",
                    low: latest.proteinLow,
                    high: latest.proteinHigh,
                    midpoint: latest.proteinMid,
                    unit: "g"
                ),
                to: dietMenu
            )
            addReadOnlyItem(
                formatted("蛋白质密度", latest.proteinPerKg, "g/kg", digits: 2),
                to: dietMenu
            )
            if let completeness = latest.recordCompleteness {
                addReadOnlyItem(
                    String(
                        format: "结构化记录完整度：%.0f 分 · 已记 %d 餐",
                        completeness,
                        latest.mealCount ?? 0
                    ),
                    to: dietMenu
                )
            }
        }

        populateRecentRecords(analytics.recentRecords ?? [])
        let recentItem = NSMenuItem(
            title: "近 7 日饮食与客观训练记录",
            action: nil,
            keyEquivalent: ""
        )
        recentItem.submenu = recentRecordsMenu
        dietMenu.addItem(recentItem)

        if let seven = analytics.rolling?.sevenDay {
            addRollingWindow("近 7 日", seven, to: dietTrendMenu)
        }
        if let fourteen = analytics.rolling?.fourteenDay {
            if !dietTrendMenu.items.isEmpty {
                dietTrendMenu.addItem(.separator())
            }
            addRollingWindow("近 14 日", fourteen, to: dietTrendMenu)
        }
        let trendItem = NSMenuItem(
            title: "7 / 14 日饮食与训练趋势",
            action: nil,
            keyEquivalent: ""
        )
        trendItem.submenu = dietTrendMenu
        dietMenu.addItem(trendItem)

        if let pairing = analytics.bodyPairing {
            addReadOnlyItem("状态：\(pairing.status)", to: dietPairingMenu)
            addReadOnlyItem(
                "同日配对 \(pairing.sameDayCount) 天 · 前日→次日 \(pairing.lagPairCount) 组",
                to: dietPairingMenu
            )
            addReadOnlyItem(
                menuPreview(pairing.explanation, maxLength: 96),
                to: dietPairingMenu
            )
            if let correlation = pairing.calorieCorrelation {
                addReadOnlyItem(
                    String(format: "热量—次晨体重变化：r=%+.2f", correlation),
                    to: dietPairingMenu
                )
            }
            if let correlation = pairing.proteinCorrelation {
                addReadOnlyItem(
                    String(format: "蛋白质—次日去脂体重变化：r=%+.2f", correlation),
                    to: dietPairingMenu
                )
            }
            dietPairingMenu.addItem(.separator())
            addReadOnlyItem("仅表示当前样本共变，不代表因果", to: dietPairingMenu)
            let pairingItem = NSMenuItem(
                title: "饮食—身体联动（研究性）",
                action: nil,
                keyEquivalent: ""
            )
            pairingItem.submenu = dietPairingMenu
            dietMenu.addItem(pairingItem)
        }

        dietMenu.addItem(.separator())
        addReadOnlyItem("个人饮食基线：\(analytics.baselineStatus)", to: dietMenu)
        addReadOnlyItem(
            "有效完整日：\(analytics.finalizedDayCount) / \(analytics.dayCount)",
            to: dietMenu
        )

        if analytics.duplicatePageCount > 0 {
            addReadOnlyItem(
                "提示：发现 \(analytics.duplicatePageCount) 个重复页面，已择优读取，未删除",
                to: dietMenu
            )
        }
        for note in analytics.notes ?? [] {
            addReadOnlyItem("提示：\(note)", to: dietMenu)
        }
        if let disclaimer = analytics.disclaimer {
            dietMenu.addItem(.separator())
            addReadOnlyItem(menuPreview(disclaimer, maxLength: 96), to: dietMenu)
        }
    }

    private func updateDietOverviewItems(_ analytics: DietAnalytics) {
        guard let latest = analytics.latest else {
            dietOverviewItem.title = "今日饮食：暂无记录"
            return
        }

        let dietPrefix = isTodayDietDate(latest.date)
            ? "今日饮食"
            : "最近饮食 \(formatDietDate(latest.date))"
        var dietParts = ["\(latest.mealCount ?? 0) 餐"]
        if let low = latest.caloriesLow, let high = latest.caloriesHigh {
            dietParts.append(String(format: "%.0f–%.0f kcal", low, high))
        } else if let midpoint = latest.caloriesMid {
            dietParts.append(String(format: "%.0f kcal", midpoint))
        }
        if let low = latest.proteinLow, let high = latest.proteinHigh {
            dietParts.append(String(format: "蛋白 %.0f–%.0f g", low, high))
        } else if let midpoint = latest.proteinMid {
            dietParts.append(String(format: "蛋白 %.0f g", midpoint))
        }
        dietOverviewItem.title = "\(dietPrefix)：\(dietParts.joined(separator: " · "))"
    }

    private func populateRecentRecords(_ records: [DietRecordPreview]) {
        guard !records.isEmpty else {
            addReadOnlyItem("近 7 日暂无记录", to: recentRecordsMenu)
            return
        }
        for record in records {
            let recordMenu = NSMenu(title: formatDietDate(record.date))
            addRecordText("早餐", record.breakfast, to: recordMenu)
            addRecordText("午餐", record.lunch, to: recordMenu)
            addRecordText("晚餐", record.dinner, to: recordMenu)
            addRecordText("加餐", record.snack, to: recordMenu)
            if let training = record.training {
                addRecordText("客观训练", training, to: recordMenu)
            }
            addReadOnlyItem(
                "营养估算：\(compactNutritionTitle(record))",
                to: recordMenu
            )
            addReadOnlyItem(
                "睡眠：\(record.sleepLogged == true ? "已记录" : "未记录")",
                to: recordMenu
            )
            var title = "\(formatDietDate(record.date)) · \(record.mealCount) 餐"
            if record.trainingLogged == true {
                title += " · 有客观训练"
            }
            if !record.isFinalized {
                title += " · 进行中"
            }
            let item = NSMenuItem(title: title, action: nil, keyEquivalent: "")
            item.submenu = recordMenu
            recentRecordsMenu.addItem(item)
        }
    }

    private func addRollingWindow(
        _ label: String,
        _ window: DietRollingWindow,
        to menu: NSMenu
    ) {
        let recorded = window.recordedDays ?? window.validDays
        let training = window.trainingDays ?? 0
        addReadOnlyItem(
            "\(label)：饮食记录 \(recorded) 天 · 有效营养 \(window.validDays) 天 · 客观训练 \(training) 天",
            to: menu
        )
        addReadOnlyItem(
            formatted("热量中值均值", window.caloriesMid, "kcal", digits: 0),
            to: menu
        )
        addReadOnlyItem(
            formatted("蛋白质中值均值", window.proteinMid, "g", digits: 1),
            to: menu
        )
        addReadOnlyItem(
            formatted("蛋白质密度", window.proteinPerKg, "g/kg", digits: 2),
            to: menu
        )
    }

    private func addRecordText(_ label: String, _ value: String?, to menu: NSMenu) {
        addReadOnlyItem(
            "\(label)：\(menuPreview(value, maxLength: 68))",
            to: menu
        )
    }

    private func compactNutritionTitle(_ record: DietRecordPreview) -> String {
        var parts: [String] = []
        if let calories = record.caloriesMid {
            parts.append(String(format: "%.0f kcal", calories))
        }
        if let protein = record.proteinMid {
            parts.append(String(format: "蛋白 %.0f g", protein))
        }
        return parts.isEmpty ? "暂无数值" : parts.joined(separator: " · ")
    }

    private func menuPreview(_ value: String?, maxLength: Int) -> String {
        guard let value else { return "未记录" }
        let compact = value.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        guard !compact.isEmpty else { return "未记录" }
        guard compact.count > maxLength else { return compact }
        return String(compact.prefix(maxLength - 1)).trimmingCharacters(
            in: .whitespacesAndNewlines
        ) + "…"
    }

    private func formatDietDate(_ value: String) -> String {
        let parser = DateFormatter()
        parser.locale = Locale(identifier: "en_US_POSIX")
        parser.dateFormat = "yyyy-MM-dd"
        guard let date = parser.date(from: value) else { return value }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "zh_CN")
        formatter.dateFormat = "M月d日"
        return formatter.string(from: date)
    }

    private func isTodayDietDate(_ value: String) -> Bool {
        let parser = DateFormatter()
        parser.locale = Locale(identifier: "en_US_POSIX")
        parser.dateFormat = "yyyy-MM-dd"
        guard let date = parser.date(from: value) else { return false }
        return Calendar.current.isDateInToday(date)
    }

    private func dietRangeTitle(
        _ label: String,
        low: Double?,
        high: Double?,
        midpoint: Double?,
        unit: String
    ) -> String {
        if let low, let high, let midpoint {
            return String(
                format: "%@：%.0f–%.0f %@（中值 %.0f）",
                label,
                low,
                high,
                unit,
                midpoint
            )
        }
        if let midpoint {
            return String(format: "%@：中值 %.0f %@", label, midpoint, unit)
        }
        return "\(label)：尚无数值"
    }

    private func updateImpedanceMenus(_ latest: LatestMeasurement) {
        pathDetailMenu.removeAllItems()
        addReadOnlyItem(
            "以下 12 项为体脂秤直接读取值",
            to: pathDetailMenu
        )
        pathDetailMenu.addItem(.separator())
        let paths: [(String, String)] = [
            ("左脚—右脚", "left_foot_to_right_foot"),
            ("左手—右手", "left_hand_to_right_hand"),
            ("左手—左脚", "left_hand_to_left_foot"),
            ("左手—右脚", "left_hand_to_right_foot"),
            ("右手—左脚", "right_hand_to_left_foot"),
            ("右手—右脚", "right_hand_to_right_foot"),
        ]
        for (label, key) in paths {
            addReadOnlyItem(
                pairedResistanceTitle(
                    label,
                    low: latest.lowFrequencyImpedanceOhm?[key],
                    high: latest.highFrequencyImpedanceOhm?[key]
                ),
                to: pathDetailMenu
            )
        }

        segmentDetailMenu.removeAllItems()
        addReadOnlyItem(
            "以下数值由六条路径作五段等效解算",
            to: segmentDetailMenu
        )
        segmentDetailMenu.addItem(.separator())
        let segments: [(String, String)] = [
            ("左臂", "left_arm_ohm"),
            ("右臂", "right_arm_ohm"),
            ("躯干", "trunk_ohm"),
            ("左腿", "left_leg_ohm"),
            ("右腿", "right_leg_ohm"),
        ]
        for (label, key) in segments {
            addReadOnlyItem(
                pairedResistanceTitle(
                    label,
                    low: latest.lowFrequencySegments?[key],
                    high: latest.highFrequencySegments?[key]
                ),
                to: segmentDetailMenu
            )
        }
        segmentDetailMenu.addItem(.separator())
        addReadOnlyItem(
            pairedDifferenceTitle(
                "手臂左右差",
                low: latest.lowFrequencySegments?["arm_asymmetry_ohm"],
                high: latest.highFrequencySegments?["arm_asymmetry_ohm"]
            ),
            to: segmentDetailMenu
        )
        addReadOnlyItem(
            pairedDifferenceTitle(
                "腿部左右差",
                low: latest.lowFrequencySegments?["leg_asymmetry_ohm"],
                high: latest.highFrequencySegments?["leg_asymmetry_ohm"]
            ),
            to: segmentDetailMenu
        )
    }

    private func updateModelMenus(_ latest: LatestMeasurement) {
        modelOverallMenu.removeAllItems()
        modelSegmentMenu.removeAllItems()
        guard let model = latest.vendorModel else {
            addReadOnlyItem(
                latest.modelStatus == "error"
                    ? "模型计算失败，原始测量仍已保存"
                    : "模型指标尚未生成",
                to: modelOverallMenu
            )
            addReadOnlyItem("—", to: modelSegmentMenu)
            return
        }

        let metrics = model.metrics
        let flags = model.flags
        addReadOnlyItem(
            "以下均由体重、资料和双频阻抗推算",
            to: modelOverallMenu
        )
        modelOverallMenu.addItem(.separator())
        addReadOnlyItem(formatted("BMI", metrics.bmi, "", digits: 1), to: modelOverallMenu)
        addReadOnlyItem(
            formatted("模型体脂率", metrics.bodyFatPercent, "%", digits: 1),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("脂肪量", metrics.fatMassKg, "kg", digits: 2),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("去脂体重", metrics.fatFreeMassKg, "kg", digits: 2),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("肌肉量", metrics.muscleMassKg, "kg", digits: 2),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("骨骼肌量", metrics.skeletalMuscleMassKg, "kg", digits: 2),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("四肢骨骼肌指数", metrics.skeletalMuscleIndex, "kg/m²", digits: 2),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("水分率", metrics.totalBodyWaterPercent, "%", digits: 1),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("水分量", metrics.totalBodyWaterMassKg, "kg", digits: 2),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("蛋白质率", metrics.proteinPercent, "%", digits: 1),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("蛋白质量", metrics.proteinMassKg, "kg", digits: 2),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("骨盐量", metrics.boneMassKg, "kg", digits: 2),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            flags.visceralFatDisplayLevel.map { "内脏脂肪等级：\($0)" }
                ?? formatted("内脏脂肪指数", metrics.visceralFat, "", digits: 1),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            formatted("推测腰臀比", metrics.waistHipRatio, "", digits: 2),
            to: modelOverallMenu
        )
        addReadOnlyItem(
            flags.basalMetabolicRate.map { "基础代谢：\($0) kcal/日" }
                ?? "基础代谢：—",
            to: modelOverallMenu
        )
        addReadOnlyItem(
            flags.bodyAge.map { "身体年龄：\($0) 岁" } ?? "身体年龄：—",
            to: modelOverallMenu
        )
        addReadOnlyItem(
            flags.score.map { "身体得分：\($0) 分" } ?? "身体得分：—",
            to: modelOverallMenu
        )
        addReadOnlyItem(
            "身体类型：\(model.bodyTypeLabel ?? "未映射")",
            to: modelOverallMenu
        )
        addReadOnlyItem(
            "身材类型：\(model.bodyShapeLabel ?? "未映射")",
            to: modelOverallMenu
        )

        addReadOnlyItem(
            "每项均为设备模型估算，并非局部直接成像",
            to: modelSegmentMenu
        )
        modelSegmentMenu.addItem(.separator())
        let bodySegments: [(String, Double?, Double?)] = [
            ("左臂", metrics.leftArmMuscleKg, metrics.leftArmFatKg),
            ("右臂", metrics.rightArmMuscleKg, metrics.rightArmFatKg),
            ("躯干", metrics.trunkMuscleKg, metrics.trunkFatKg),
            ("左腿", metrics.leftLegMuscleKg, metrics.leftLegFatKg),
            ("右腿", metrics.rightLegMuscleKg, metrics.rightLegFatKg),
        ]
        for (label, muscle, fat) in bodySegments {
            addReadOnlyItem(
                segmentCompositionTitle(label, muscle: muscle, fat: fat),
                to: modelSegmentMenu
            )
        }
    }

    private func updatePersonalAnalyticsMenus(_ latest: LatestMeasurement) {
        [trendMenu, structureMenu, balanceMenu, hydrationMenu, qualityMenu]
            .forEach { $0.removeAllItems() }
        guard let analytics = latest.personalAnalytics else {
            [trendMenu, structureMenu, balanceMenu, hydrationMenu, qualityMenu]
                .forEach { addReadOnlyItem("个人分析尚未生成", to: $0) }
            return
        }

        let trend = analytics.trend
        addReadOnlyItem(
            "基线：\(trend.baselineStatus) · 置信度 \(trend.confidence)",
            to: trendMenu
        )
        addReadOnlyItem(
            "数据：\(trend.measurementCount) 次 · \(trend.dayCount) 天 · 跨度 \(String(format: "%.1f", trend.spanDays)) 天",
            to: trendMenu
        )
        trendMenu.addItem(.separator())
        addReadOnlyItem(
            formatted("可信体重", trend.trustedWeightKg, "kg", digits: 2),
            to: trendMenu
        )
        addReadOnlyItem(
            formattedSigned("近期体重变化", trend.weightChangeRecentKg, "kg", digits: 2),
            to: trendMenu
        )
        addReadOnlyItem(
            formattedSigned("体重趋势", trend.weightSlopeKgWeek, "kg/周", digits: 3),
            to: trendMenu
        )
        addReadOnlyItem(
            formattedSigned("体脂趋势", trend.bodyFatSlopePPWeek, "百分点/周", digits: 3),
            to: trendMenu
        )
        addReadOnlyItem(
            formattedSigned("脂肪趋势", trend.fatMassSlopeKgWeek, "kg/周", digits: 3),
            to: trendMenu
        )
        addReadOnlyItem(
            formattedSigned("去脂趋势", trend.fatFreeMassSlopeKgWeek, "kg/周", digits: 3),
            to: trendMenu
        )
        addReadOnlyItem(
            formattedSigned(
                "骨骼肌趋势",
                trend.skeletalMuscleSlopeKgWeek,
                "kg/周",
                digits: 3
            ),
            to: trendMenu
        )
        trendMenu.addItem(.separator())
        addReadOnlyItem(
            "身体重组：\(analytics.recomposition.status)",
            to: trendMenu
        )
        addReadOnlyItem(
            "变化解释：\(analytics.changeExplanation)",
            to: trendMenu
        )

        let structure = analytics.structure
        addReadOnlyItem(
            "以下指数继承体成分模型误差",
            to: structureMenu
        )
        structureMenu.addItem(.separator())
        addReadOnlyItem(
            formatted("FMI 脂肪指数", structure.fmi, "kg/m²", digits: 2),
            to: structureMenu
        )
        addReadOnlyItem(
            formatted("FFMI 去脂指数", structure.ffmi, "kg/m²", digits: 2),
            to: structureMenu
        )
        addReadOnlyItem(
            formatted("ASMI 四肢肌肉指数", structure.asmi, "kg/m²", digits: 2),
            to: structureMenu
        )
        addReadOnlyItem(
            formatted(
                "脂肪/骨骼肌",
                structure.fatToSkeletalMuscleRatio,
                "",
                digits: 3
            ),
            to: structureMenu
        )
        addReadOnlyItem(
            formatted(
                "躯干/四肢脂肪",
                structure.trunkToLimbFatRatio,
                "",
                digits: 3
            ),
            to: structureMenu
        )
        structureMenu.addItem(.separator())
        for target in ["12", "15", "18"] {
            addReadOnlyItem(
                formatted(
                    "保持去脂体重时 \(target)% 体脂",
                    structure.targetWeights?[target],
                    "kg",
                    digits: 2
                ),
                to: structureMenu
            )
        }
        if let note = structure.targetNote {
            addReadOnlyItem(note, to: structureMenu)
        }

        let balance = analytics.balance
        addReadOnlyItem(balance.status, to: balanceMenu)
        balanceMenu.addItem(.separator())
        addReadOnlyItem(
            formattedSigned(
                "低频手臂阻抗左右差",
                balance.lowArmImpedancePercent,
                "%",
                digits: 2
            ),
            to: balanceMenu
        )
        addReadOnlyItem(
            formattedSigned(
                "高频手臂阻抗左右差",
                balance.highArmImpedancePercent,
                "%",
                digits: 2
            ),
            to: balanceMenu
        )
        addReadOnlyItem(
            formattedSigned(
                "低频腿部阻抗左右差",
                balance.lowLegImpedancePercent,
                "%",
                digits: 2
            ),
            to: balanceMenu
        )
        addReadOnlyItem(
            formattedSigned(
                "高频腿部阻抗左右差",
                balance.highLegImpedancePercent,
                "%",
                digits: 2
            ),
            to: balanceMenu
        )
        balanceMenu.addItem(.separator())
        addReadOnlyItem(
            formattedSigned("手臂肌肉左右差", balance.armMusclePercent, "%", digits: 2),
            to: balanceMenu
        )
        addReadOnlyItem(
            formattedSigned("腿部肌肉左右差", balance.legMusclePercent, "%", digits: 2),
            to: balanceMenu
        )
        addReadOnlyItem(
            formattedSigned("手臂脂肪左右差", balance.armFatPercent, "%", digits: 2),
            to: balanceMenu
        )
        addReadOnlyItem(
            formattedSigned("腿部脂肪左右差", balance.legFatPercent, "%", digits: 2),
            to: balanceMenu
        )
        if let direction = balance.directionNote {
            addReadOnlyItem(direction, to: balanceMenu)
        }
        if let limit = balance.clinicalLimit {
            addReadOnlyItem(limit, to: balanceMenu)
        }

        let hydration = analytics.hydration
        addReadOnlyItem(
            "水分/接触：\(hydration.status)",
            to: hydrationMenu
        )
        addReadOnlyItem(
            formatted(
                "当前双频阻抗比",
                hydration.dualFrequencyRatio,
                "",
                digits: 5
            ),
            to: hydrationMenu
        )
        addReadOnlyItem(
            formatted(
                "个人基线比值",
                hydration.baselineRatio,
                "",
                digits: 5
            ),
            to: hydrationMenu
        )
        addReadOnlyItem(
            formatted(
                "水分/接触扰动",
                hydration.disturbanceScore,
                "/100",
                digits: 1
            ),
            to: hydrationMenu
        )
        hydrationMenu.addItem(.separator())
        let recovery = analytics.recovery
        addReadOnlyItem("恢复信号：\(recovery.status)", to: hydrationMenu)
        addReadOnlyItem(
            formatted("秤上恢复信号", recovery.score, "/100", digits: 1),
            to: hydrationMenu
        )
        addReadOnlyItem(
            formatted(
                "近期心率基线",
                recovery.heartRateBaseline,
                "bpm",
                digits: 1
            ),
            to: hydrationMenu
        )
        hydrationMenu.addItem(.separator())
        addReadOnlyItem(
            "个人信号：\(analytics.fingerprint.status)",
            to: hydrationMenu
        )
        addReadOnlyItem(
            formatted(
                "个人信号一致性",
                analytics.fingerprint.similarityScore,
                "/100",
                digits: 1
            ),
            to: hydrationMenu
        )
        if let note = recovery.note {
            addReadOnlyItem(note, to: hydrationMenu)
        }

        let quality = analytics.quality
        addReadOnlyItem(
            quality.score.map {
                "本次技术质量：\(quality.label ?? "—") · \(String(format: "%.0f", $0))/100"
            } ?? "本次技术质量：—",
            to: qualityMenu
        )
        qualityMenu.addItem(.separator())
        for note in quality.notes ?? [] {
            addReadOnlyItem(note, to: qualityMenu)
        }
        if let limit = quality.physiologyLimit {
            qualityMenu.addItem(.separator())
            addReadOnlyItem(limit, to: qualityMenu)
        }
        if analytics.alerts.isEmpty {
            addReadOnlyItem("当前没有个人趋势提醒", to: qualityMenu)
        } else {
            qualityMenu.addItem(.separator())
            for alert in analytics.alerts {
                addReadOnlyItem("提醒：\(alert)", to: qualityMenu)
            }
        }
    }

    private func configureAccuracyMenu() {
        accuracyMenu.removeAllItems()
        addReadOnlyItem("直接读取：体重、12 路双频阻抗、心率字段", to: accuracyMenu)
        addReadOnlyItem("阻抗会受脚手接触、皮温、水分和运动影响", to: accuracyMenu)
        accuracyMenu.addItem(.separator())
        addReadOnlyItem("模型估算：体脂、肌肉、水分、蛋白质、骨盐", to: accuracyMenu)
        addReadOnlyItem("模型估算：内脏脂肪、腰臀比、BMR、身体年龄", to: accuracyMenu)
        addReadOnlyItem("身体得分、类型和身材是规则分类", to: accuracyMenu)
        accuracyMenu.addItem(.separator())
        addReadOnlyItem("骨盐量不是骨密度；内脏脂肪不是 CT/MRI", to: accuracyMenu)
        addReadOnlyItem("基础代谢不是呼吸量热实测；腰臀比不是皮尺实测", to: accuracyMenu)
        addReadOnlyItem("更适合固定条件看长期趋势，不用于医疗诊断", to: accuracyMenu)
    }

    private func addReadOnlyItem(_ title: String, to menu: NSMenu) {
        let item = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        item.isEnabled = false
        menu.addItem(item)
    }

    private func pairedResistanceTitle(
        _ label: String,
        low: Double?,
        high: Double?
    ) -> String {
        guard let low, let high else { return "\(label)：—" }
        return String(format: "%@：低 %.2f Ω · 高 %.2f Ω", label, low, high)
    }

    private func pairedDifferenceTitle(
        _ label: String,
        low: Double?,
        high: Double?
    ) -> String {
        guard let low, let high else { return "\(label)：—" }
        return String(format: "%@：低 %+.2f Ω · 高 %+.2f Ω", label, low, high)
    }

    private func segmentCompositionTitle(
        _ label: String,
        muscle: Double?,
        fat: Double?
    ) -> String {
        guard let muscle, let fat else { return "\(label)：—" }
        return String(
            format: "%@：肌肉 %.2f kg · 脂肪 %.2f kg",
            label,
            muscle,
            fat
        )
    }

    private func updateStatusBarTitle(
        latest: LatestMeasurement?,
        collectorState: String
    ) {
        switch collectorState {
        case "已发现体脂秤", "正在连接":
            statusItem.button?.title = " 正在连接…"
        case "请赤脚站上秤并拉起手柄":
            statusItem.button?.title = " 请上秤"
        case "测量已保存":
            if let latest {
                let fat = latest.scaleBodyFatPercent.map {
                    String(format: "%.1f%%", $0)
                } ?? "—"
                statusItem.button?.title =
                    String(format: " 已保存 %.2f kg · %@", latest.weightKg, fat)
            } else {
                statusItem.button?.title = " 测量已保存"
            }
        case "正在校验测量":
            statusItem.button?.title = " 正在校验…"
        case "测量未通过":
            statusItem.button?.title = " 测量未通过"
        case "采集异常", "后台服务未启动":
            statusItem.button?.title = " 采集异常"
        default:
            if let latest {
                let fat = latest.scaleBodyFatPercent.map {
                    String(format: "%.1f%%", $0)
                } ?? "—"
                statusItem.button?.title =
                    String(format: " %.2f kg · %@", latest.weightKg, fat)
            } else {
                statusItem.button?.title = " 等待测量"
            }
        }
    }

    private func readSnapshot() -> ScaleSnapshot? {
        let agent = installDirectory.appendingPathComponent("scale_agent.py")
        guard FileManager.default.fileExists(atPath: agent.path) else { return nil }

        let process = Process()
        let pipe = Pipe()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = [agent.path, "--summary"]
        process.standardOutput = pipe
        process.standardError = Pipe()
        do {
            try process.run()
            process.waitUntilExit()
            guard process.terminationStatus == 0 else { return nil }
            let data = pipe.fileHandleForReading.readDataToEndOfFile()
            return try JSONDecoder().decode(ScaleSnapshot.self, from: data)
        } catch {
            return nil
        }
    }

    private func readCollectorState() -> String {
        let logURL = installDirectory.appendingPathComponent("data/agent.log")
        guard let handle = try? FileHandle(forReadingFrom: logURL) else {
            return "后台服务未启动"
        }
        defer { try? handle.close() }
        let end = (try? handle.seekToEnd()) ?? 0
        let start = end > 16_384 ? end - 16_384 : 0
        try? handle.seek(toOffset: start)
        let data = handle.readDataToEndOfFile()
        guard let text = String(data: data, encoding: .utf8) else {
            return "等待体脂秤"
        }

        for line in text.split(separator: "\n").reversed() {
            guard
                let lineData = String(line).data(using: .utf8),
                let object = try? JSONSerialization.jsonObject(with: lineData) as? [String: Any],
                let event = object["event"] as? String
            else { continue }
            switch event {
            case "scanning", "timeout", "collector_start":
                return "等待体脂秤"
            case "found":
                return "已发现体脂秤"
            case "connected", "handshake_start", "identity_verified", "authenticated":
                return "正在连接"
            case "ready":
                return "请赤脚站上秤并拉起手柄"
            case "measurement":
                return "正在校验测量"
            case "stored_measurement":
                if let accepted = object["accepted"] as? Bool, !accepted {
                    return "测量未通过"
                }
                return "测量已保存"
            case "error", "receive_error", "decrypt_failed":
                return "采集异常"
            default:
                continue
            }
        }
        return "等待体脂秤"
    }

    private var launchDomain: String {
        "gui/\(getuid())"
    }

    @discardableResult
    private func runLaunchctl(_ arguments: [String]) -> Bool {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        process.arguments = arguments
        process.standardOutput = Pipe()
        process.standardError = Pipe()
        do {
            try process.run()
            process.waitUntilExit()
            return process.terminationStatus == 0
        } catch {
            return false
        }
    }

    private func ensureCollectorServiceRunning() {
        let service = "\(launchDomain)/\(collectorLaunchAgentLabel)"
        if runLaunchctl(["print", service]) {
            return
        }
        let launchAgent = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent(
                "Library/LaunchAgents/\(collectorLaunchAgentLabel).plist"
            )
        guard FileManager.default.fileExists(atPath: launchAgent.path) else {
            return
        }
        _ = runLaunchctl(["bootstrap", launchDomain, launchAgent.path])
        _ = runLaunchctl(["enable", service])
        _ = runLaunchctl(["kickstart", service])
    }

    private func formatDate(_ value: String) -> String {
        let parser = ISO8601DateFormatter()
        parser.formatOptions = [.withInternetDateTime]
        guard let date = parser.date(from: value) else { return value }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "zh_CN")
        formatter.dateFormat = "M月d日 HH:mm:ss"
        return formatter.string(from: date)
    }

    private func formatted(
        _ label: String,
        _ value: Double?,
        _ unit: String,
        digits: Int
    ) -> String {
        guard let value else { return "\(label)：—" }
        let suffix = unit.isEmpty ? "" : " \(unit)"
        return "\(label)：\(String(format: "%.\(digits)f", value))\(suffix)"
    }

    private func formattedSigned(
        _ label: String,
        _ value: Double?,
        _ unit: String,
        digits: Int
    ) -> String {
        guard let value else { return "\(label)：样本不足" }
        let suffix = unit.isEmpty ? "" : " \(unit)"
        return "\(label)：\(String(format: "%+.\(digits)f", value))\(suffix)"
    }

    private func showMeasurementNotification(_ latest: LatestMeasurement) {
        let content = UNMutableNotificationContent()
        content.title = "达哥的私人黑诊所：测量已保存"
        let fat = latest.scaleBodyFatPercent.map {
            String(format: "，体脂 %.1f%%", $0)
        } ?? ""
        let alert = latest.personalAnalytics?.alerts.first.map {
            "；提醒：\($0)"
        } ?? ""
        content.body = String(
            format: "体重 %.2f kg%@%@",
            latest.weightKg,
            fat,
            alert
        )
        content.sound = .default
        let request = UNNotificationRequest(
            identifier: "scale-\(latest.id)",
            content: content,
            trigger: nil
        )
        UNUserNotificationCenter.current().add(request)
    }

    @objc private func openNotion() {
        guard let notionURL else { return }
        NSWorkspace.shared.open(notionURL)
    }

    @objc private func openDailyNotion() {
        guard let notionDailyURL else { return }
        NSWorkspace.shared.open(notionDailyURL)
    }

    @objc private func openDataDirectory() {
        NSWorkspace.shared.open(installDirectory.appendingPathComponent("data"))
    }

    @objc private func quitApplication() {
        timer?.invalidate()
        _ = runLaunchctl([
            "bootout",
            "\(launchDomain)/\(collectorLaunchAgentLabel)",
        ])
        NSApp.terminate(nil)
    }

    @objc private func setupNotionDirect() {
        let setup = installDirectory.appendingPathComponent(
            "setup-notion-direct.command"
        )
        if FileManager.default.fileExists(atPath: setup.path) {
            NSWorkspace.shared.open(setup)
        }
    }

    @objc private func syncNotionNow() {
        let agent = installDirectory.appendingPathComponent("scale_agent.py")
        guard FileManager.default.fileExists(atPath: agent.path) else { return }
        syncItem.title = "Notion：正在同步并刷新饮食训练…"
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = [agent.path, "--sync-now"]
        process.standardOutput = Pipe()
        process.standardError = Pipe()
        process.terminationHandler = { [weak self] _ in
            DispatchQueue.main.async {
                self?.refresh()
            }
        }
        try? process.run()
    }

    @objc private func refreshDietLocal() {
        let agent = installDirectory.appendingPathComponent("scale_agent.py")
        guard FileManager.default.fileExists(atPath: agent.path) else { return }
        syncItem.title = "Notion：正在只读刷新饮食训练…"
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = [agent.path, "--refresh-diet-local"]
        process.standardOutput = Pipe()
        process.standardError = Pipe()
        process.terminationHandler = { [weak self] _ in
            DispatchQueue.main.async {
                self?.refresh()
            }
        }
        try? process.run()
    }

    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification,
        withCompletionHandler completionHandler:
            @escaping (UNNotificationPresentationOptions) -> Void
    ) {
        completionHandler([.banner, .sound])
    }
}

let application = NSApplication.shared
let delegate = AppDelegate()
application.delegate = delegate
application.run()
