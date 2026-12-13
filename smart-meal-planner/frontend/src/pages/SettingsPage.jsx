import React, { useState, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { Save } from 'lucide-react';
import toast from 'react-hot-toast';
import SettingsService from '../services/SettingsService';
import { useAuth } from '../context/AuthContext.jsx';
import NutritionGoalSettings from '../components/NutritionGoalSettings';

const dietaryOptions = [
  "vegetarian",
  "vegan",
  "pescatarian",
  "gluten_free",
  "dairy_free",
  "keto",
  "low_carb",
  "paleo",
  "halal",
  "kosher",
  "nut_free",
  "low_sodium",
  "high_protein",
  "mediterranean",
];

const SettingsPage = () => {
  const { t, i18n } = useTranslation();
  const [formData, setFormData] = useState({
    postal_code: 'H4T 1V6',
    household_size: 4,
    dietary_preferences: [],
    budget_limit: 200,
    allergies: [],
    preferred_brands: [],
    avoided_brands: [],
    ui_language: 'en',
    assistant_language: 'en',
  });
  const [savrPrefsModified, setSavrPrefsModified] = useState(false);

  const { currentUser } = useAuth();

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData(prev => ({ ...prev, [name]: value }));
  };

  const handleDietaryChange = (e) => {
    const { value, checked } = e.target;
    setFormData(prev => {
      const newPreferences = checked
        ? [...prev.dietary_preferences, value]
        : prev.dietary_preferences.filter(pref => pref !== value);
      return { ...prev, dietary_preferences: newPreferences };
    });
  };

  useEffect(() => {
    if (!currentUser) return;

    const fetchSettings = async () => {
      try {
        const response = await SettingsService.getUserSettings(currentUser.id);
        setFormData({
          postal_code: response.data.postal_code,
          household_size: response.data.household_size,
          dietary_preferences: Array.isArray(response.data.dietary_preferences)
            ? response.data.dietary_preferences
            : [],
          budget_limit: 200, // Not in model, keeping in state for now
          allergies: Array.isArray(response.data.allergies) ? response.data.allergies : [],
          preferred_brands: Array.isArray(response.data.preferred_brands) ? response.data.preferred_brands : [],
          avoided_brands: Array.isArray(response.data.avoided_brands) ? response.data.avoided_brands : [],
          ui_language: response.data.ui_language || i18n.language || 'en',
          assistant_language: response.data.assistant_language || 'en',
        });
      } catch (error) {
        toast.error(t('failed_to_load_settings'));
        console.error(error);
      }
    };
    fetchSettings();
  }, [currentUser, t]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const settingsToUpdate = {
      postal_code: formData.postal_code,
      household_size: parseInt(formData.household_size, 10),
      dietary_preferences: formData.dietary_preferences,
      allergies: formData.allergies,
      ...(savrPrefsModified
        ? {
            preferred_brands: formData.preferred_brands,
            avoided_brands: formData.avoided_brands,
            ui_language: formData.ui_language,
            assistant_language: formData.assistant_language,
          }
        : {}),
    };

    const toastId = toast.loading(t('saving_settings'));
    try {
      await SettingsService.updateUserSettings(currentUser.id, settingsToUpdate);
      toast.success(t('settings_saved_successfully'), { id: toastId });
    } catch (error) {
      toast.error(t('failed_to_save_settings'), { id: toastId });
      console.error(error);
    }
  };

  return (
    <div className="max-w-2xl mx-auto">
      <h1 className="text-3xl font-bold text-gray-900 dark:text-white mb-8 transition-colors">{t('settings_title')}</h1>

      <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 overflow-hidden transition-colors">
        <form onSubmit={handleSubmit} className="p-6 space-y-6">

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
             <div>
                <label htmlFor="postal_code" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{t('postal_code')}</label>
                <input
                  id="postal_code"
                  type="text"
                  name="postal_code"
                  value={formData.postal_code}
                  onChange={handleChange}
                  className="block w-full rounded-lg border-gray-300 dark:border-gray-600 dark:bg-gray-900 dark:text-white shadow-sm focus:border-primary-500 focus:ring-primary-500 sm:text-sm p-2.5 border transition-colors"
                />
             </div>

             <div>
                <label htmlFor="household_size" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{t('household_size')}</label>
                <select
                   id="household_size"
                   name="household_size"
                   value={formData.household_size}
                   onChange={handleChange}
                   className="block w-full rounded-lg border-gray-300 dark:border-gray-600 dark:bg-gray-900 dark:text-white shadow-sm focus:border-primary-500 focus:ring-primary-500 sm:text-sm p-2.5 border transition-colors"
                >
                  <option value="1">{t('person_one')}</option>
                  <option value="2">{t('people_two')}</option>
                  <option value="3">{t('people_three')}</option>
                  <option value="4">{t('people_four')}</option>
                  <option value="5">{t('people_five_plus')}</option>
                </select>
             </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">{t('dietary_preferences')}</label>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
              {dietaryOptions.map(option => (
                <label key={option} className="flex items-center space-x-3">
                  <input
                    type="checkbox"
                    name="dietary_preferences"
                    value={option}
                    checked={formData.dietary_preferences.includes(option)}
                    onChange={handleDietaryChange}
                    className="h-4 w-4 rounded border-gray-300 dark:border-gray-600 dark:bg-gray-900 text-primary-600 focus:ring-primary-500 transition-colors"
                  />
                  <span className="text-sm text-gray-700 dark:text-gray-300">{t(option)}</span>
                </label>
              ))}
            </div>
          </div>

          <div>
             <label htmlFor="allergies" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{t('excluded_ingredients')}</label>
             <input
                id="allergies"
                type="text"
                name="allergies"
                value={Array.isArray(formData.allergies) ? formData.allergies.join(', ') : formData.allergies}
                onChange={(e) => {
                    const value = e.target.value;
                    setFormData(prev => ({
                        ...prev,
                        allergies: value.split(',').map(s => s.trim()).filter(s => s !== '')
                    }));
                }}
                placeholder="e.g. peanuts, cilantro, shellfish"
                className="block w-full rounded-lg border-gray-300 dark:border-gray-600 dark:bg-gray-900 dark:text-white shadow-sm focus:border-primary-500 focus:ring-primary-500 sm:text-sm p-2.5 border transition-colors"
             />
          </div>

          <div>
             <label htmlFor="budget_limit" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{t('weekly_budget')}</label>
             <div className="relative rounded-md shadow-sm">
                <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3">
                   <span className="text-gray-500 dark:text-gray-400 sm:text-sm">$</span>
                </div>
                <input
                   id="budget_limit"
                   type="number"
                   name="budget_limit"
                   value={formData.budget_limit}
                   onChange={handleChange}
                   className="block w-full rounded-lg border-gray-300 dark:border-gray-600 dark:bg-gray-900 dark:text-white pl-7 pr-12 focus:border-primary-500 focus:ring-primary-500 sm:text-sm p-2.5 border transition-colors"
                />
             </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <label htmlFor="preferred_brands" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                {t('preferred_brands', 'Preferred Brands (comma separated)')}
              </label>
              <input
                id="preferred_brands"
                type="text"
                name="preferred_brands"
                value={Array.isArray(formData.preferred_brands) ? formData.preferred_brands.join(', ') : formData.preferred_brands}
                onChange={(e) => {
                  setSavrPrefsModified(true);
                  setFormData((prev) => ({
                    ...prev,
                    preferred_brands: e.target.value.split(',').map((s) => s.trim()).filter(Boolean),
                  }));
                }}
                placeholder="e.g. Natrel, Liberté, PC"
                className="block w-full rounded-lg border-gray-300 dark:border-gray-600 dark:bg-gray-900 dark:text-white shadow-sm focus:border-primary-500 focus:ring-primary-500 sm:text-sm p-2.5 border transition-colors"
              />
            </div>

            <div>
              <label htmlFor="avoided_brands" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                {t('avoided_brands', 'Avoided Brands (comma separated)')}
              </label>
              <input
                id="avoided_brands"
                type="text"
                name="avoided_brands"
                value={Array.isArray(formData.avoided_brands) ? formData.avoided_brands.join(', ') : formData.avoided_brands}
                onChange={(e) => {
                  setSavrPrefsModified(true);
                  setFormData((prev) => ({
                    ...prev,
                    avoided_brands: e.target.value.split(',').map((s) => s.trim()).filter(Boolean),
                  }));
                }}
                placeholder="e.g. No Name"
                className="block w-full rounded-lg border-gray-300 dark:border-gray-600 dark:bg-gray-900 dark:text-white shadow-sm focus:border-primary-500 focus:ring-primary-500 sm:text-sm p-2.5 border transition-colors"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <label htmlFor="language" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{t('language')}</label>
              <select
                id="language"
                name="ui_language"
                value={formData.ui_language || i18n.language}
                onChange={(e) => {
                  const val = e.target.value;
                  setSavrPrefsModified(true);
                  setFormData((prev) => ({ ...prev, ui_language: val }));
                  i18n.changeLanguage(val);
                }}
                className="block w-full rounded-lg border-gray-300 dark:border-gray-600 dark:bg-gray-900 dark:text-white shadow-sm focus:border-primary-500 focus:ring-primary-500 sm:text-sm p-2.5 border transition-colors"
              >
                <option value="en">English</option>
                <option value="fr">Français</option>
              </select>
            </div>

            <div>
              <label htmlFor="assistant_language" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{t('assistant_language', 'Assistant Language')}</label>
              <select
                id="assistant_language"
                name="assistant_language"
                value={formData.assistant_language || 'en'}
                onChange={(e) => {
                  setSavrPrefsModified(true);
                  setFormData((prev) => ({ ...prev, assistant_language: e.target.value }));
                }}
                className="block w-full rounded-lg border-gray-300 dark:border-gray-600 dark:bg-gray-900 dark:text-white shadow-sm focus:border-primary-500 focus:ring-primary-500 sm:text-sm p-2.5 border transition-colors"
              >
                <option value="en">English</option>
                <option value="fr">Français</option>
              </select>
            </div>
          </div>

          <div className="pt-4 border-t border-gray-100 dark:border-gray-700 flex justify-end">
             <button
                type="submit"
                className="flex items-center gap-2 bg-primary-600 text-white px-6 py-2.5 rounded-lg font-medium hover:bg-primary-700 shadow-sm"
             >
                <Save className="w-4 h-4" />
                {t('save_changes')}
             </button>
          </div>
        </form>
      </div>
      <NutritionGoalSettings />
    </div>
  );
};

export default SettingsPage;
