#!/usr/bin/env python3
"""Idempotently add AIDL android.hardware.gatekeeper.IGatekeeper fallback to system/vold/Decrypt.cpp."""
from pathlib import Path
import sys

path = Path(sys.argv[1])
src = path.read_text()

MARKER = "VerifyAidlGatekeeper("
if MARKER in src:
    print("AIDL Gatekeeper patch already applied.")
    sys.exit(0)

HELPER = r'''
#include <android/binder_ibinder.h>
#include <android/binder_parcel.h>
#include <android/binder_parcel_utils.h>
#include <android/binder_status.h>

static bool ReadHardwareAuthTokenFromParcel(const AParcel* parcel, HardwareAuthToken* outToken) {
	int32_t startPos = AParcel_getDataPosition(parcel);
	int32_t hatSize = 0;
	if (AParcel_readInt32(parcel, &hatSize) != STATUS_OK || hatSize < 4) return false;
	if (AParcel_readInt64(parcel, &outToken->challenge) != STATUS_OK) return false;
	if (AParcel_readInt64(parcel, &outToken->userId) != STATUS_OK) return false;
	if (AParcel_readInt64(parcel, &outToken->authenticatorId) != STATUS_OK) return false;
	int32_t authType = 0;
	if (AParcel_readInt32(parcel, &authType) != STATUS_OK) return false;
	outToken->authenticatorType = static_cast<HardwareAuthenticatorType>(authType);
	int32_t tsPresent = 0;
	if (AParcel_readInt32(parcel, &tsPresent) != STATUS_OK) return false;
	if (tsPresent != 0) {
		int32_t tsStart = AParcel_getDataPosition(parcel);
		int32_t tsSize = 0;
		if (AParcel_readInt32(parcel, &tsSize) != STATUS_OK || tsSize < 4) return false;
		if (AParcel_readInt64(parcel, &outToken->timestamp.milliSeconds) != STATUS_OK) return false;
		AParcel_setDataPosition(parcel, tsStart + tsSize);
	}
	if (::ndk::AParcel_readVector(parcel, &outToken->mac) != STATUS_OK) return false;
	AParcel_setDataPosition(parcel, startPos + hatSize);
	return true;
}

static AIBinder_Class* getAidlGatekeeperClass() {
	static AIBinder_Class* cls = AIBinder_Class_define(
		"android.hardware.gatekeeper.IGatekeeper",
		[](void*) -> void* { return nullptr; },
		[](void*) {},
		[](AIBinder*, transaction_code_t, const AParcel*, AParcel*) -> binder_status_t {
			return STATUS_UNKNOWN_TRANSACTION;
		});
	return cls;
}

static bool VerifyAidlGatekeeper(int32_t uid, int64_t challenge,
                                 const uint8_t* handle, size_t handle_len,
                                 const uint8_t* pwd, size_t pwd_len,
                                 HardwareAuthToken* outToken,
                                 int32_t* outStatusCode) {
	AIBinder* raw = nullptr;
	for (int attempt = 0; attempt < 30 && raw == nullptr; ++attempt) {
		raw = AServiceManager_checkService("android.hardware.gatekeeper.IGatekeeper/default");
		if (raw == nullptr) usleep(100000);
	}
	if (raw == nullptr) {
		printf("failed to get AIDL gatekeeper service\n");
		return false;
	}
	::ndk::SpAIBinder binder(raw);
	if (!AIBinder_associateClass(binder.get(), getAidlGatekeeperClass())) {
		printf("failed to associate AIDL gatekeeper binder class\n");
		return false;
	}
	AParcel* in = nullptr;
	AParcel* out = nullptr;
	binder_status_t res = AIBinder_prepareTransaction(binder.get(), &in);
	if (res == STATUS_OK) res = AParcel_writeInt32(in, uid);
	if (res == STATUS_OK) res = AParcel_writeInt64(in, challenge);
	if (res == STATUS_OK) res = AParcel_writeByteArray(in, reinterpret_cast<const int8_t*>(handle), static_cast<int32_t>(handle_len));
	if (res == STATUS_OK) res = AParcel_writeByteArray(in, reinterpret_cast<const int8_t*>(pwd), static_cast<int32_t>(pwd_len));
	if (res != STATUS_OK) {
		AParcel_delete(in);
		printf("failed to prepare AIDL gatekeeper parcel: %d\n", res);
		return false;
	}
	res = AIBinder_transact(binder.get(), FIRST_CALL_TRANSACTION + 3 /* verify */, &in, &out, 0);
	if (res != STATUS_OK || out == nullptr) {
		if (out) AParcel_delete(out);
		printf("AIDL gatekeeper transact failed: %d\n", res);
		return false;
	}
	AStatus* status = nullptr;
	res = AParcel_readStatusHeader(out, &status);
	bool ok = (res == STATUS_OK && status != nullptr && AStatus_isOk(status));
	if (status) AStatus_delete(status);
	if (!ok) {
		AParcel_delete(out);
		printf("AIDL gatekeeper returned binder exception\n");
		return false;
	}
	int32_t present = 0;
	int32_t parcelableSize = 0;
	int32_t statusCode = -1;
	int32_t timeoutMs = 0;
	int32_t hatPresent = 0;
	res = AParcel_readInt32(out, &present);
	if (res != STATUS_OK || present == 0) {
		AParcel_delete(out);
		printf("AIDL gatekeeper returned empty response\n");
		return false;
	}
	int32_t startPos = AParcel_getDataPosition(out);
	res = AParcel_readInt32(out, &parcelableSize);
	if (res == STATUS_OK) res = AParcel_readInt32(out, &statusCode);
	if (res == STATUS_OK) res = AParcel_readInt32(out, &timeoutMs);
	if (res == STATUS_OK) res = AParcel_readInt32(out, &hatPresent);
	if (outStatusCode) *outStatusCode = statusCode;
	bool verified = false;
	if (res == STATUS_OK && statusCode >= 0 && hatPresent != 0 && outToken != nullptr) {
		if (ReadHardwareAuthTokenFromParcel(out, outToken)) {
			verified = true;
		}
	}
	if (parcelableSize >= 4) {
		AParcel_setDataPosition(out, startPos + parcelableSize);
	}
	AParcel_delete(out);
	if (!verified) {
		printf("AIDL gatekeeper verify failed: status=%d timeout=%d hat=%d\n", statusCode, timeoutMs, hatPresent);
	}
	return verified;
}

'''

ANCHOR = "inline std::string hidlVec2String"
assert ANCHOR in src, "Anchor not found in Decrypt.cpp"
src = src.replace(ANCHOR, HELPER + ANCHOR, 1)

OLD_BLOCK = '''\t\t\tandroid::sp<android::hardware::gatekeeper::V1_0::IGatekeeper> gk_device;
\t\t\tgk_device = ::android::hardware::gatekeeper::V1_0::IGatekeeper::getService();
\t\t\tif (gk_device == nullptr) {
\t\t\t\tprintf("failed to get gatekeeper service\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}
\t\t\tif (pwd.handle_len <= 0) {
\t\t\t\tprintf("no password handle supplied\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}
\t\t\tandroid::hardware::hidl_vec<uint8_t> pwd_handle_hidl;
\t\t\tpwd_handle_hidl.setToExternal(const_cast<uint8_t *>((const uint8_t *)pwd.password_handle), pwd.handle_len);
\t\t\tvoid* gk_pwd_token = PersonalizedHashBinary(PERSONALIZATION_USER_GK_AUTH, (char*)&password_token[0], PASSWORD_TOKEN_SIZE);
\t\t\tif (!gk_pwd_token) {
\t\t\t\tprintf("malloc error getting gatekeeper_key\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}
\t\t\tandroid::hardware::hidl_vec<uint8_t> gk_pwd_token_hidl;
\t\t\tGKResponse gkResponse;
\t\t\tgk_pwd_token_hidl.setToExternal(const_cast<uint8_t *>((const uint8_t *)gk_pwd_token), SHA512_DIGEST_LENGTH);
\t\t\tandroid::hardware::Return<void> hwRet =
\t\t\t\tgk_device->verify(fakeUid(user_id), 0 /* challenge */,
\t\t\t\t\t\t\t\t  pwd_handle_hidl,
\t\t\t\t\t\t\t\t  gk_pwd_token_hidl,
\t\t\t\t\t\t\t\t  [&gkResponse]
\t\t\t\t\t\t\t\t\t// []
\t\t\t\t\t\t\t\t\t(const android::hardware::gatekeeper::V1_0::GatekeeperResponse &rsp) {
\t\t\t\t\t\t\t\t\t\t// ret = static_cast<int>(rsp.code); // propagate errors
\t\t\t\t\t\t\t\t\t\tif (rsp.code >= android::hardware::gatekeeper::V1_0::GatekeeperStatusCode::STATUS_OK) {
\t\t\t\t\t\t\t\t\t\t\tgkResponse = GKResponse::ok({rsp.data.begin(), rsp.data.end()});
\t\t\t\t\t\t\t\t\t\t\tconst hw_auth_token_t* hwAuthToken =
\t\t\t\t\t\t\t\t\t\t\t\treinterpret_cast<const hw_auth_token_t*>(gkResponse.payload().data());
\t\t\t\t\t\t\t\t\t\t\tHardwareAuthToken authToken;
\t\t\t\t\t\t\t\t\t\t\tauthToken.timestamp.milliSeconds = betoh64(hwAuthToken->timestamp);
\t\t\t\t\t\t\t\t\t\t\tauthToken.challenge = hwAuthToken->challenge;
\t\t\t\t\t\t\t\t\t\t\tauthToken.userId = hwAuthToken->user_id;
\t\t\t\t\t\t\t\t\t\t\tauthToken.authenticatorId = hwAuthToken->authenticator_id;
\t\t\t\t\t\t\t\t\t\t\tauthToken.authenticatorType = static_cast<HardwareAuthenticatorType>(
\t\t\t\t\t\t\t\t\t\t\t\t\tbetoh32(hwAuthToken->authenticator_type));
\t\t\t\t\t\t\t\t\t\t\tauthToken.mac.assign(&hwAuthToken->hmac[0], &hwAuthToken->hmac[32]);
\t\t\t\t\t\t\t\t\t\t\tAIBinder* authzAIBinder = AServiceManager_getService("android.security.authorization");
\t\t\t\t\t\t\t\t\t\t\t::ndk::SpAIBinder binder(authzAIBinder);
\t\t\t\t\t\t\t\t\t\t\tauto service = aidl::android::security::authorization::IKeystoreAuthorization::fromBinder(binder);
\t\t\t\t\t\t\t\t\t\t\tif (service == NULL) {
\t\t\t\t\t\t\t\t\t\t\t\tprintf("error: could not connect to keystore service\\n");
\t\t\t\t\t\t\t\t\t\t\t\tALOGE("error: could not connect to keystore service\\n");
\t\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t\t\tauto binder_result = service->addAuthToken(authToken);
\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t );
\t\t\tfree(gk_pwd_token);
\t\t\tif (!hwRet.isOk()) {
\t\t\t\tprintf("gatekeeper verification failed\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}'''

NEW_BLOCK = '''\t\t\tif (pwd.handle_len <= 0) {
\t\t\t\tprintf("no password handle supplied\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}
\t\t\tvoid* gk_pwd_token = PersonalizedHashBinary(PERSONALIZATION_USER_GK_AUTH, (char*)&password_token[0], PASSWORD_TOKEN_SIZE);
\t\t\tif (!gk_pwd_token) {
\t\t\t\tprintf("malloc error getting gatekeeper_key\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}
\t\t\tandroid::sp<android::hardware::gatekeeper::V1_0::IGatekeeper> gk_device;
\t\t\tgk_device = ::android::hardware::gatekeeper::V1_0::IGatekeeper::tryGetService();
\t\t\tif (gk_device != nullptr) {
\t\t\t\tandroid::hardware::hidl_vec<uint8_t> pwd_handle_hidl;
\t\t\t\tpwd_handle_hidl.setToExternal(const_cast<uint8_t *>((const uint8_t *)pwd.password_handle), pwd.handle_len);
\t\t\t\tandroid::hardware::hidl_vec<uint8_t> gk_pwd_token_hidl;
\t\t\t\tGKResponse gkResponse;
\t\t\t\tgk_pwd_token_hidl.setToExternal(const_cast<uint8_t *>((const uint8_t *)gk_pwd_token), SHA512_DIGEST_LENGTH);
\t\t\t\tandroid::hardware::Return<void> hwRet =
\t\t\t\t\tgk_device->verify(fakeUid(user_id), 0 /* challenge */,
\t\t\t\t\t\t\t\t\t  pwd_handle_hidl,
\t\t\t\t\t\t\t\t\t  gk_pwd_token_hidl,
\t\t\t\t\t\t\t\t\t  [&gkResponse]
\t\t\t\t\t\t\t\t\t\t(const android::hardware::gatekeeper::V1_0::GatekeeperResponse &rsp) {
\t\t\t\t\t\t\t\t\t\t\tif (rsp.code >= android::hardware::gatekeeper::V1_0::GatekeeperStatusCode::STATUS_OK) {
\t\t\t\t\t\t\t\t\t\t\t\tgkResponse = GKResponse::ok({rsp.data.begin(), rsp.data.end()});
\t\t\t\t\t\t\t\t\t\t\t\tconst hw_auth_token_t* hwAuthToken =
\t\t\t\t\t\t\t\t\t\t\t\t\treinterpret_cast<const hw_auth_token_t*>(gkResponse.payload().data());
\t\t\t\t\t\t\t\t\t\t\t\tHardwareAuthToken authToken;
\t\t\t\t\t\t\t\t\t\t\t\tauthToken.timestamp.milliSeconds = betoh64(hwAuthToken->timestamp);
\t\t\t\t\t\t\t\t\t\t\t\tauthToken.challenge = hwAuthToken->challenge;
\t\t\t\t\t\t\t\t\t\t\t\tauthToken.userId = hwAuthToken->user_id;
\t\t\t\t\t\t\t\t\t\t\t\tauthToken.authenticatorId = hwAuthToken->authenticator_id;
\t\t\t\t\t\t\t\t\t\t\t\tauthToken.authenticatorType = static_cast<HardwareAuthenticatorType>(
\t\t\t\t\t\t\t\t\t\t\t\t\t\tbetoh32(hwAuthToken->authenticator_type));
\t\t\t\t\t\t\t\t\t\t\t\tauthToken.mac.assign(&hwAuthToken->hmac[0], &hwAuthToken->hmac[32]);
\t\t\t\t\t\t\t\t\t\t\t\tAIBinder* authzAIBinder = AServiceManager_getService("android.security.authorization");
\t\t\t\t\t\t\t\t\t\t\t\t::ndk::SpAIBinder binder(authzAIBinder);
\t\t\t\t\t\t\t\t\t\t\t\tauto service = aidl::android::security::authorization::IKeystoreAuthorization::fromBinder(binder);
\t\t\t\t\t\t\t\t\t\t\t\tif (service == NULL) {
\t\t\t\t\t\t\t\t\t\t\t\t\tprintf("error: could not connect to keystore service\\n");
\t\t\t\t\t\t\t\t\t\t\t\t\tALOGE("error: could not connect to keystore service\\n");
\t\t\t\t\t\t\t\t\t\t\t\t} else {
\t\t\t\t\t\t\t\t\t\t\t\t\tservice->addAuthToken(authToken);
\t\t\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t );
\t\t\t\tfree(gk_pwd_token);
\t\t\t\tif (!hwRet.isOk()) {
\t\t\t\t\tprintf("gatekeeper verification failed\\n");
\t\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t\t}
\t\t\t} else {
\t\t\t\tHardwareAuthToken authToken;
\t\t\t\tint32_t aidlStatus = -1;
\t\t\t\tbool aidlOk = VerifyAidlGatekeeper(
\t\t\t\t\tfakeUid(user_id), 0,
\t\t\t\t\treinterpret_cast<const uint8_t*>(pwd.password_handle), pwd.handle_len,
\t\t\t\t\treinterpret_cast<const uint8_t*>(gk_pwd_token), SHA512_DIGEST_LENGTH,
\t\t\t\t\t&authToken, &aidlStatus);
\t\t\t\tfree(gk_pwd_token);
\t\t\t\tif (!aidlOk) {
\t\t\t\t\tprintf("AIDL gatekeeper verification failed\\n");
\t\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t\t}
\t\t\t\tAIBinder* authzAIBinder = AServiceManager_getService("android.security.authorization");
\t\t\t\t::ndk::SpAIBinder binder(authzAIBinder);
\t\t\t\tauto service = aidl::android::security::authorization::IKeystoreAuthorization::fromBinder(binder);
\t\t\t\tif (service == NULL) {
\t\t\t\t\tprintf("error: could not connect to keystore service\\n");
\t\t\t\t\tALOGE("error: could not connect to keystore service\\n");
\t\t\t\t} else {
\t\t\t\t\tservice->addAuthToken(authToken);
\t\t\t\t}
\t\t\t}'''

assert OLD_BLOCK in src, "Expected Gatekeeper block not found in Decrypt.cpp"
src = src.replace(OLD_BLOCK, NEW_BLOCK, 1)
path.write_text(src)
print("Successfully patched Decrypt.cpp with AIDL Gatekeeper fallback.")
